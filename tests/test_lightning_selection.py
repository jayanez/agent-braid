# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-090 T006: paired, synchronized selection (REQ-008 to REQ-011, REQ-031, REQ-034, REQ-035, REQ-041).

Scoring is a fake; no rollout is spent. Exact p-values are checked against brute-force enumeration.
"""
from __future__ import annotations

import copy
import dataclasses
import itertools
import json
import math
import unittest
from fractions import Fraction
from unittest import mock
from statistics import NormalDist

from agent_braid import lightning_selection as sel
from agent_braid import lightning_stats as stats

# OD-3, OD-4, OD-7 and OD-16 as recorded at T001; the module takes them as parameters.
DELTA, TARGET, ALPHA, POWER, MAX_CHALLENGERS = 0.02, 0.12, 0.05, 0.80, 3


def items(prefix, count, start=0):
    return [sel.Item(f'{prefix}{i}', f'{prefix} prompt number {i}', f'fp-{prefix}{i}')
            for i in range(start, start + count)]


def config(**overrides):
    confirmation = overrides.pop('confirmation_items', items('c', 252))
    values = dict(rule='halving', test='a', challengers=3, elimination_items=items('e', 400),
                  confirmation_items=confirmation, confirmation_sha256=sel.slice_digest(confirmation),
                  discordance=0.30, discordance_upper=0.33, family_alpha=ALPHA, power=POWER, margin=DELTA,
                  target=TARGET, max_candidates=10, max_challengers=MAX_CHALLENGERS, cost_ratio=8, rho=0.5,
                  cap=6000, gamma=0.001)
    values.update(overrides)
    return sel.configure(**values)


class FakeScorer:
    """Valid repetitions per (arm, item id) from a table (default: per-arm), recording every call."""

    def __init__(self, valid, default=0):
        self.valid, self.default, self.calls = valid, default, []

    def count(self, arm, item_id):
        rule = self.valid.get(arm, self.default)
        return rule(item_id) if callable(rule) else rule

    def __call__(self, arms, items_, repetitions):
        self.calls.append((tuple(arms), tuple(i.id for i in items_), repetitions))
        return {arm: {i.id: [r < self.count(arm, i.id) for r in range(repetitions)] for i in items_} for arm in arms}


def plan_formula(discordance, target, margin, alpha_prime, power):
    sigma = math.sqrt(discordance - target ** 2)
    z = NormalDist().inv_cdf(1 - alpha_prime) + NormalDist().inv_cdf(power)
    return math.ceil((z * sigma / (target - margin)) ** 2)


class SelectionTests(unittest.TestCase):
    def test_paired_same_slice(self):
        """SC-011: every arm is scored on identical prompt and repetition identifiers; the statistic is paired."""
        cfg = config(challengers=2)
        scorer = FakeScorer({'inc': lambda i: int(i[1:]) % 4, 'x': lambda i: (int(i[1:]) + 1) % 4,
                             'y': lambda i: 3 if int(i[1:]) % 2 else 0})
        result = sel.eliminate(cfg, 'inc', ['x', 'y'], scorer)
        self.assertTrue(scorer.calls)
        for arms, ids, reps in scorer.calls:      # one call per round: every arm, same items, same repetitions
            self.assertEqual(arms[0], 'inc')
            self.assertEqual(reps, cfg.elimination_repetitions)
        first = result['rounds'][0]
        r = cfg.elimination_repetitions
        for arm in ('x', 'y'):
            expected = sum(min(scorer.count(arm, i), r) - min(scorer.count('inc', i), r) for i in first['items'])
            self.assertAlmostEqual(first['meanDifference'][arm], expected / (r * len(first['items'])))

    def test_slice_sizing(self):
        """SC-013: plan.md confirmation size at 0.05/3 with sigma_m^2 = 0.30 - 0.07^2, r* = 3; Delta 0.35 refused."""
        needed = plan_formula(0.30, 0.07, 0.02, 0.05 / 3, 0.80)
        cfg = config(target=0.07, confirmation_items=items('c', needed), cap=20000, elimination_items=items('e', 2000))
        self.assertEqual(cfg.confirmation_size, needed)
        self.assertEqual(cfg.elimination_repetitions, 3)
        self.assertEqual(needed, stats.confirmation_size(discordance=0.30, discordance_upper=0.33, family_alpha=0.05,
                                                         max_challengers=3, power=0.80, margin=0.02, target=0.07))
        with self.assertRaises(stats.SizingError) as caught:
            config(target=0.35)
        self.assertEqual(caught.exception.code, 'target-exceeds-discordance-bound')

    def test_synchronized_rounds(self):
        """SC-014: three candidates receive the same item identifiers before any is dropped."""
        for rule, extra in (('halving', {}), ('sysr', {}), ('racing', {'race_alpha': 0.05, 'race_batch': 8})):
            with self.subTest(rule=rule):
                cfg = config(rule=rule, **extra)
                scorer = FakeScorer({'inc': 1, 'a': 3, 'b': 2, 'c': 0})
                result = sel.eliminate(cfg, 'inc', ['a', 'b', 'c'], scorer)
                first_arms, first_ids, _ = scorer.calls[0]
                self.assertEqual(set(first_arms), {'inc', 'a', 'b', 'c'})
                self.assertEqual(result['rounds'][0]['arms'], ['inc', 'a', 'b', 'c'])
                seen = [i for _, ids, _ in scorer.calls for i in ids]
                self.assertEqual(len(seen), len(set(seen)))       # every round takes new items, in slice order
                self.assertEqual(seen, [i.id for i in cfg.elimination_items[:len(seen)]])
                self.assertEqual(result['finalists'], ['a'])

    def test_incumbent_kept(self):
        """SC-015: an elimination advantage above the margin does not replace; the confirmation slice decides."""
        cfg = config(challengers=2)
        elimination_ids = {i.id for i in cfg.elimination_items}
        scorer = FakeScorer({'inc': lambda i: 0 if i in elimination_ids else 2,
                             'x': lambda i: 3 if i in elimination_ids else 2, 'y': 0})
        result = sel.select(cfg, 'inc', ['x', 'y'], scorer)
        rounds = result['elimination']['rounds']
        self.assertTrue(rounds)                                   # elimination ran
        self.assertEqual(rounds[-1]['meanDifference']['x'], 1.0)  # an elimination advantage far above the margin
        self.assertEqual(result['elimination']['finalists'], ['x'])
        self.assertFalse(result['replaced'])
        self.assertEqual(result['selected'], 'inc')
        test = result['confirmation']['tests'][0]
        self.assertEqual((test['wins'], test['losses']), (0, 0))
        confirmation_calls = [ids for _, ids, _ in scorer.calls if ids and ids[0].startswith('c')]
        self.assertEqual(confirmation_calls, [tuple(i.id for i in cfg.confirmation_items)])
        # Mutation control: the same challenger, better on the confirmation slice too, replaces.
        scorer = FakeScorer({'inc': lambda i: 0 if i in elimination_ids else 1, 'x': 3, 'y': 0})
        self.assertTrue(sel.select(cfg, 'inc', ['x', 'y'], scorer)['replaced'])

    def test_minimum_slice_rejected(self):
        """SC-036: a 5-prompt slice at discordance 0.30, OD-4 power and OD-3 delta and Delta is underpowered."""
        needed = plan_formula(0.30, TARGET, DELTA, ALPHA / MAX_CHALLENGERS, POWER)
        self.assertEqual(needed, 252)    # the OD-3 worked figure
        with self.assertRaises(stats.SizingError) as caught:
            config(confirmation_items=items('c', 5))
        self.assertEqual(caught.exception.code, 'underpowered-slice')
        self.assertEqual(caught.exception.needed, 252)
        self.assertIn('252', str(caught.exception))
        config(confirmation_items=items('c', 252))   # control: the needed size is accepted

    def test_confirmation_slice_disjoint(self):
        """SC-039: a confirmation slice sharing one prompt (by id, fingerprint or normalized text) is rejected."""
        base = items('c', 252)
        elimination = items('e', 400)
        shared = {
            'id': dataclasses.replace(base[0], id='e7'),
            'fingerprint': dataclasses.replace(base[0], fingerprint='fp-e7'),
            'text': dataclasses.replace(base[0], text='E PROMPT, number 7!'),
        }
        for key, item in shared.items():
            with self.subTest(key=key), self.assertRaises(sel.SelectionError) as caught:
                config(elimination_items=elimination, confirmation_items=[item] + base[1:])
            self.assertEqual(caught.exception.code, 'slices-not-disjoint')
        config(elimination_items=elimination, confirmation_items=base)   # control

    def test_holm_family(self):
        """SC-040: raw p-values 0.01, 0.03 and 0.04 at family-wise 0.05: Holm rejects only the first."""
        self.assertEqual(stats.holm_reject([0.01, 0.03, 0.04], 0.05), [True, False, False])
        # Through the decision: three finalists under test (c) whose raw p-values all lie below 0.05.
        cfg = config(test='c', gamma=None, margin=0.0, target=0.10, confirmation_items=items('c', 300),
                     discordance=0.30, discordance_upper=0.33)
        def p(w, l):
            return stats.sign_test(w, l)
        counts = {'x': (20, 5), 'y': None, 'z': None}
        pairs = [(w, l) for w in range(5, 60) for l in range(0, 60)]
        counts['y'] = next(wl for wl in pairs if 0.025 < p(*wl) < 0.035)
        counts['z'] = next(wl for wl in pairs if 0.035 < p(*wl) < 0.05)
        self.assertLess(p(*counts['x']), ALPHA / 3)
        decision = sel.replacement_decision(cfg, counts, ['x', 'y', 'z'])
        self.assertEqual([t['rejected'] for t in decision['tests']], [True, False, False])
        self.assertTrue(all(t['pvalue'] < ALPHA for t in decision['tests']))   # unadjusted would reject all three
        self.assertEqual(decision['winner'], 'x')

    def test_gepa_apo_use_paired(self):
        """SC-024 (owner decision of 2026-11-29): every round's survivors come from the paired elimination, not from
        GEPA's minibatch acceptance or APO's top-k beam; the replacement test runs once, at the end."""
        all_cases, strong = sel_sha('PASS:ALL\n'), sel_sha(STRONG)
        for kind in ('gepa', 'apo'):
            with self.subTest(kind=kind):
                spec072 = OptimizerRuns(self, kind).run()                 # no selection: SPEC-072 behaviour
                self.assertNotIn('selection', spec072)
                self.assertEqual(spec072['bestSha256'], all_cases)
                paired = OptimizerRuns(self, kind, selection=optimizer_selection()).run()
                if kind == 'gepa':   # the minibatch winner is accepted by SPEC-072 and rejected by the paired round
                    self.assertTrue(spec072['rounds'][0]['accepted'])
                    self.assertEqual([(r['child'], r['accepted']) for r in paired['rounds'][:2]],
                                     [(all_cases, False), (strong, True)])
                else:                # APO's top-k beam keeps the minibatch winner; the paired round keeps STRONG
                    self.assertEqual(spec072['rounds'][0]['beam'], [all_cases])
                    self.assertEqual(paired['rounds'][0]['beam'], [strong])
                chosen = paired['selection']
                self.assertEqual((chosen['candidates'], paired['bestSha256'], chosen['replaced']), (1, strong, True))
                journal = chosen['journal']
                self.assertEqual(journal['challengers'], [strong])
                self.assertEqual(sel.replay_selection(journal)['sha256'], chosen['decisionSha256'])

    def test_cap_does_not_shrink_slice(self):
        """SC-049: a session cap smaller than the sized slice is rejected with the needed size."""
        rollouts = (MAX_CHALLENGERS + 1) * 252 * sel.CONFIRMATION_REPETITIONS
        with self.assertRaises(stats.SizingError) as caught:
            config(cap=rollouts - 1)
        self.assertEqual(caught.exception.code, 'cap-below-confirmation-slice')
        self.assertEqual(caught.exception.needed, rollouts)
        self.assertIn(str(rollouts), str(caught.exception))
        with self.assertRaises(stats.SizingError) as caught:
            config(cap=rollouts + 1)           # the slice fits but no elimination round does
        self.assertEqual(caught.exception.code, 'cap-leaves-no-elimination')
        accepted = config(cap=caught.exception.needed)
        self.assertEqual(len(accepted.confirmation_items), 252)   # never shrunk
        self.assertEqual(accepted.elimination_budget, caught.exception.needed - rollouts)


class ConfigurationTests(unittest.TestCase):
    def test_refusals(self):
        cases = {
            'unknown-rule': dict(rule='thompson'),
            'unknown-test': dict(test='z'),
            'too-many-candidates': dict(challengers=11),
            'gamma-required': dict(gamma=None),
            'gamma-unused': dict(test='b'),
            'mcnemar-needs-zero-margin': dict(test='c', gamma=None),
            'racing-options-unused': dict(race_batch=5),
            'confirmation-not-frozen': dict(confirmation_sha256='sha256:' + '0' * 64),
            'duplicate-item': dict(elimination_items=items('e', 3) + items('e', 1)),
            'empty-slice': dict(elimination_items=[]),
        }
        for code, overrides in cases.items():
            with self.subTest(code=code), self.assertRaises(sel.SelectionError) as caught:
                config(**overrides)
            self.assertEqual(caught.exception.code, code)
        with self.assertRaises(sel.SelectionError):
            config(gamma=ALPHA / MAX_CHALLENGERS)   # gamma at the level could never reject
        with self.assertRaises(ValueError):
            config(rule='racing', race_alpha=None, race_batch=5)

    def test_elimination_slice_must_hold_the_budget(self):
        with self.assertRaises(stats.SizingError) as caught:
            config(elimination_items=items('e', 10))
        self.assertEqual(caught.exception.code, 'elimination-slice-too-small')
        cfg = config(elimination_items=items('e', caught.exception.needed))
        self.assertEqual(sel.elimination_capacity('halving', 3, cfg.elimination_budget,
                                                  cfg.elimination_repetitions), caught.exception.needed)

    def test_confirmation_slice_cannot_change_after_configuration(self):
        cfg = config(challengers=1)
        changed = dataclasses.replace(cfg, confirmation_items=tuple(items('c', 252, start=1)))
        with self.assertRaises(sel.SelectionError) as caught:
            sel.confirm(changed, 'inc', ['x'], FakeScorer({}))
        self.assertEqual(caught.exception.code, 'confirmation-not-frozen')

    def test_the_freeze_binds_the_exact_text(self):
        base = items('c', 3)
        edited = [dataclasses.replace(base[0], text=base[0].text.upper())] + base[1:]
        self.assertEqual(sel.normalized_text(edited[0].text), sel.normalized_text(base[0].text))
        self.assertNotEqual(sel.slice_digest(edited), sel.slice_digest(base))

    def test_an_exhausted_elimination_slice_is_refused(self):
        cfg = config(challengers=3)
        short = dataclasses.replace(cfg, elimination_items=cfg.elimination_items[:2])
        with self.assertRaises(sel.SelectionError) as caught:
            sel.eliminate(short, 'inc', ['x', 'y', 'z'], FakeScorer({}))
        self.assertEqual(caught.exception.code, 'elimination-slice-exhausted')

    def test_evaluation_shape_is_checked(self):
        cfg = config(challengers=2)
        def short(arms, items_, repetitions):
            return {arm: {i.id: [True] * (repetitions - 1) for i in items_} for arm in arms}
        def missing(arms, items_, repetitions):
            return {arm: {i.id: [True] * repetitions for i in items_} for arm in arms[:-1]}
        for scorer in (short, missing):
            with self.subTest(scorer=scorer.__name__), self.assertRaises(sel.SelectionError) as caught:
                sel.eliminate(cfg, 'inc', ['x', 'y'], scorer)
            self.assertEqual(caught.exception.code, 'evaluation-shape')
        with self.assertRaises(sel.SelectionError):
            sel.eliminate(cfg, 'x', ['x', 'y'], FakeScorer({}))     # arm names must be distinct


class EliminationPlanTests(unittest.TestCase):
    def test_halving_plan_splits_the_budget_over_rounds(self):
        self.assertEqual(sel._halving_survivors(10), [10, 5, 3, 2])
        plan = sel.elimination_plan('halving', 10, 4000, 3)
        self.assertEqual(plan, [1000 // (3 * 11), 1000 // (3 * 6), 1000 // (3 * 4), 1000 // (3 * 3)])
        cost = sum(n * 3 * (s + 1) for n, s in zip(plan, [10, 5, 3, 2]))
        self.assertLessEqual(cost, 4000)

    def test_sysr_plan_is_the_largest_schedule_within_budget(self):
        for k, budget, reps in ((10, 4000, 3), (3, 500, 1), (5, 2000, 3)):
            with self.subTest(k=k, budget=budget):
                plan = sel.elimination_plan('sysr', k, budget, reps)
                self.assertEqual(len(plan), k - 1)
                cost = sum(n * reps * (k - phase + 2) for phase, n in enumerate(plan, start=1))
                self.assertLessEqual(cost, budget)
                self.assertGreater(plan[0], 0)
                cumulative = list(itertools.accumulate(plan))
                self.assertEqual(cumulative, sorted(cumulative))
                # One more unit of scale no longer fits (maximality).
                scales = [n for n in range(k, budget + k + 2) if sel._sysr_cost(k, n, reps) <= budget]
                self.assertEqual(sel._sysr_schedule(k, max(scales)), cumulative)

    def test_minimum_budget_is_the_smallest_that_runs(self):
        for rule in ('halving', 'sysr', 'racing'):
            with self.subTest(rule=rule):
                minimum = sel.minimum_elimination_budget(rule, 10, 3, 10)
                self.assertTrue(sel._plan_runs(rule, 10, minimum, 3, 10))
                self.assertFalse(any(sel._plan_runs(rule, 10, b, 3, 10) for b in range(minimum)))
                if rule != 'racing':
                    self.assertTrue(all(sel.elimination_plan(rule, 10, minimum, 3)))   # every round has data
        self.assertEqual(sel.minimum_elimination_budget('racing', 10, 3, 10), 3 * 11 * 10)

    def test_one_challenger_needs_no_elimination(self):
        cfg = config(challengers=1)
        scorer = FakeScorer({})
        result = sel.eliminate(cfg, 'inc', ['x'], scorer)
        self.assertEqual((result['rounds'], result['finalists'], result['rollouts']), ([], ['x'], 0))
        self.assertEqual(scorer.calls, [])


class EliminationTests(unittest.TestCase):
    def test_halving_keeps_the_best_half_each_round(self):
        cfg = config(challengers=5, elimination_items=items('e', 2000), cap=12000)
        quality = {'inc': 1, 'a': 0, 'b': 3, 'c': 2, 'd': 1, 'e': 2}
        result = sel.eliminate(cfg, 'inc', list('abcde'), FakeScorer(quality))
        self.assertEqual([r['dropped'] for r in result['rounds']], [['a', 'd'], ['e'], ['c']])
        self.assertEqual(result['finalists'], ['b'])
        self.assertLessEqual(result['rollouts'], cfg.elimination_budget)

    def test_sysr_rejects_one_per_phase(self):
        cfg = config(rule='sysr', challengers=4, elimination_items=items('e', 2000))
        result = sel.eliminate(cfg, 'inc', ['a', 'b', 'c', 'd'], FakeScorer({'a': 3, 'b': 2, 'c': 1, 'd': 0}))
        self.assertEqual([r['dropped'] for r in result['rounds']], [['d'], ['c'], ['b']])
        self.assertEqual(result['finalists'], ['a'])
        self.assertLessEqual(result['rollouts'], cfg.elimination_budget)

    def test_ties_break_by_input_order(self):
        cfg = config(challengers=4, elimination_items=items('e', 2000))
        result = sel.eliminate(cfg, 'inc', ['d', 'c', 'b', 'a'], FakeScorer({}, default=2))
        self.assertEqual(result['finalists'], ['d'])

    def test_racing_drops_significantly_worse_and_can_spend_the_budget(self):
        cfg = config(rule='racing', challengers=3, gamma=0.001, race_alpha=0.05, race_batch=10)
        result = sel.eliminate(cfg, 'inc', ['a', 'b', 'c'], FakeScorer({'a': 3, 'b': 0, 'c': 0}))
        self.assertEqual(result['rounds'][0]['dropped'], ['b', 'c'])     # 10 straight wins: 2^-10 <= 0.05
        self.assertEqual((result['finalists'], result['stop']), (['a'], 'one-survivor'))
        # Indistinguishable challengers: no drop, the budget is spent and at most the OD-7 maximum go on.
        cfg = config(rule='racing', challengers=5, race_alpha=0.05, race_batch=10, cap=4500,
                     elimination_items=items('e', 2000))
        result = sel.eliminate(cfg, 'inc', list('abcde'), FakeScorer({}, default=1))
        self.assertEqual(result['stop'], 'budget-spent')
        self.assertEqual(result['finalists'], ['a', 'b', 'c'])
        self.assertLessEqual(result['rollouts'], cfg.elimination_budget)
        self.assertGreater(result['rollouts'], cfg.elimination_budget - cfg.elimination_repetitions * 6)


def trinomial_tail(n, p_plus, p_minus, t):
    p_zero = 1 - p_plus - p_minus
    return sum(math.comb(n, b) * math.comb(n - b, c) * p_plus ** b * p_minus ** c * p_zero ** (n - b - c)
               for b in range(n + 1) for c in range(n - b + 1) if b - c >= t)


class UnconditionalTestTests(unittest.TestCase):
    def test_difference_tail_matches_the_trinomial(self):
        for n, pp, pm in ((7, 0.2, 0.1), (5, 0.5, 0.5), (6, 0.0, 0.3)):
            tail = sel._difference_tail(n, pp, pm)
            for t in range(-n, n + 1):
                self.assertAlmostEqual(tail[t + n], trinomial_tail(n, pp, pm, t), places=12)

    def test_tail_increases_with_the_advantage_at_fixed_discordance(self):
        n, q = 9, 0.4
        for t in range(-n, n + 1):
            values = [sel._difference_tail(n, (q + a) / 2, (q - a) / 2)[t + n] for a in (-0.4, -0.1, 0.0, 0.2, 0.4)]
            self.assertTrue(all(a <= b + 1e-12 for a, b in zip(values, values[1:])), values)

    def test_exact_size_over_the_null(self):
        """P(p <= level) <= level at every null point (advantage <= margin), by enumeration of the trinomial."""
        n, margin = 12, 0.05
        for gamma in (0.0, 0.002):
            pvalues = {(b, c): sel.unconditional_pvalue(b, c, n, margin, gamma)
                       for b in range(n + 1) for c in range(n - b + 1)}
            for level in (0.05 / 3, 0.05, 0.2):
                worst = 0.0
                for q in [i / 20 for i in range(21)]:
                    for a in (min(margin, q), min(margin, q) - 0.05, -q):
                        if a < -q:
                            continue
                        pp, pm = (q + a) / 2, (q - a) / 2
                        size = sum(math.comb(n, b) * math.comb(n - b, c) * pp ** b * pm ** c
                                   * (1 - pp - pm) ** (n - b - c)
                                   for (b, c), p in pvalues.items() if p <= level)
                        worst = max(worst, size)
                self.assertLessEqual(worst, level + 1e-12, (gamma, level))

    def test_gamma_trades_conservatism(self):
        full = sel.unconditional_pvalue(40, 15, 250, 0.02, 0.0)
        restricted = sel.unconditional_pvalue(40, 15, 250, 0.02, 0.001)
        self.assertLess(restricted, full)
        self.assertGreaterEqual(restricted, 0.001)
        # Berger-Boos adds gamma: an overwhelming result has p-value gamma plus a vanishing supremum.
        self.assertAlmostEqual(sel.unconditional_pvalue(30, 0, 30, 0.0, 0.01), 0.01, places=6)
        self.assertGreaterEqual(sel.unconditional_pvalue(30, 0, 30, 0.0, 0.01), 0.01)
        self.assertEqual(sel.unconditional_pvalue(0, 0, 10, 0.0, 0.0), 1.0)
        with self.assertRaises(ValueError):
            sel.unconditional_pvalue(5, 6, 10, 0.0, 0.0)

    def test_grid_is_fine_enough(self):
        """Against an independent scan 5 to 10 times finer: relative error below 1e-4, including the interior supremum
        near q = 1 that appears when t and the slice size have opposite parity."""
        for n, b, c in ((60, 12, 3), (60, 8, 6), (61, 20, 2), (61, 9, 0), (60, 21, 2), (61, 21, 2)):
            with self.subTest(n=n, t=b - c):
                p = sel.unconditional_pvalue(b, c, n, 0.02, 0.0)
                fine = max(sel._null_tail(n, 0.02, i / 1000, b - c) for i in range(1001))
                fine = max(fine, max(sel._null_tail(n, 0.02, i / 100000, b - c) for i in range(90000, 100001, 10)))
                self.assertLessEqual(p, fine + 1e-12)
                self.assertLessEqual(fine - p, 1e-4 * fine)


def brute_sign_flip(wins, losses, prompts, margin):
    d = Fraction(margin)
    values = [-d] * (prompts - wins - losses) + [1 - d] * wins + [-1 - d] * losses
    observed = sum(values)
    hits = sum(1 for signs in itertools.product((1, -1), repeat=prompts)
               if sum(s * abs(v) for s, v in zip(signs, values)) >= observed)
    return float(Fraction(hits, 2 ** prompts))


class SignFlipTests(unittest.TestCase):
    def test_matches_brute_force(self):
        for wins, losses, prompts, margin in ((3, 1, 8, 0.02), (4, 0, 10, 0.0), (2, 2, 7, 0.1), (0, 3, 6, 0.02),
                                              (5, 1, 9, 0.25)):
            with self.subTest(wins=wins, losses=losses, margin=margin):
                self.assertEqual(sel.sign_flip_pvalue(wins, losses, prompts, margin),
                                 brute_sign_flip(wins, losses, prompts, margin))

    def test_at_zero_margin_it_is_the_sign_test(self):
        for wins, losses, prompts in ((7, 2, 40), (0, 0, 5), (3, 9, 30)):
            self.assertEqual(sel.sign_flip_pvalue(wins, losses, prompts, 0.0), stats.sign_test(wins, losses))


class McNemarTests(unittest.TestCase):
    def test_conditional_test_is_one_sided_and_needs_zero_margin(self):
        self.assertEqual(sel.confirmation_pvalue('c', wins=9, losses=1, prompts=50, margin=0.0),
                         stats.sign_test(9, 1))
        with self.assertRaises(sel.SelectionError):
            sel.confirmation_pvalue('c', wins=9, losses=1, prompts=50, margin=0.02)
        with self.assertRaises(sel.SelectionError):
            sel.confirmation_pvalue('a', wins=9, losses=1, prompts=50, margin=0.02)
        with self.assertRaises(sel.SelectionError):
            sel.confirmation_pvalue('d', wins=9, losses=1, prompts=50, margin=0.02)


class SelectTests(unittest.TestCase):
    def test_end_to_end_replaces_only_on_the_confirmation_slice(self):
        cfg = config(challengers=4, test='b', gamma=None)
        scorer = FakeScorer({'inc': 1, 'a': 1, 'b': 3, 'c': 0, 'd': 2})
        result = sel.select(cfg, 'inc', list('abcd'), scorer)
        self.assertEqual((result['selected'], result['replaced']), ('b', True))
        self.assertEqual(result['elimination']['finalists'], ['b'])
        self.assertEqual(result['rollouts'],
                         result['elimination']['rollouts'] + 2 * 252 * sel.CONFIRMATION_REPETITIONS)
        # Majority pass needs 2 of 3: an arm valid on 1 of 3 everywhere never passes.
        weak = FakeScorer({'inc': 1, 'a': 1, 'b': 1, 'c': 0, 'd': 0})
        self.assertFalse(sel.select(cfg, 'inc', list('abcd'), weak)['replaced'])



def journal_configuration(**overrides):
    confirmation = overrides.pop('confirmation_items', items('c', 252))
    values = dict(rule='halving', test='b', challengers=4, elimination_items=items('e', 400),
                  confirmation_items=confirmation, confirmation_sha256=sel.slice_digest(confirmation),
                  discordance=0.30, discordance_upper=0.33, family_alpha=ALPHA, power=POWER, margin=DELTA,
                  target=TARGET, max_candidates=10, max_challengers=MAX_CHALLENGERS, cost_ratio=8, rho=0.5,
                  cap=6000)
    values.update(overrides)
    return values


SEEDS = {'blockOrder': 20261130}
FROZEN = {'protocol': 'sha256:' + 'a' * 64, 'incumbent': 'sha256:' + 'b' * 64}


def varied_scorer():
    """Arms that differ per item, so every round and the confirmation test see mixed outcomes."""
    return FakeScorer({'inc': lambda i: int(i[1:]) % 3, 'a': lambda i: (int(i[1:]) * 7) % 4,
                       'b': lambda i: 3 if int(i[1:]) % 5 else 1, 'c': lambda i: (int(i[1:]) + 2) % 4,
                       'd': lambda i: 2})


def inputs(journal):
    return sel.inputs_sha256(journal['configuration'], journal['incumbent'], journal['challengers'],
                             journal['seeds'], journal['frozen'])


def non_float_leaves(value, path=()):
    if isinstance(value, dict):
        for key, inner in value.items():
            yield from non_float_leaves(inner, path + (key,))
    elif isinstance(value, list):
        for index, inner in enumerate(value):
            yield from non_float_leaves(inner, path + (index,))
    elif not isinstance(value, float):
        yield path


def edited(value, path):
    out = copy.deepcopy(value)
    target = out
    for key in path[:-1]:
        target = target[key]
    old = target[path[-1]]
    target[path[-1]] = (not old if isinstance(old, bool) else old + 1 if isinstance(old, int)
                        else old + 'x' if isinstance(old, str) else 'x' if old is None else None)
    return out


class ReplayTests(unittest.TestCase):
    def setUp(self):
        self.scorer = varied_scorer()
        self.journal = sel.journal_selection(journal_configuration(), 'inc', list('abcd'), self.scorer,
                                             seeds=SEEDS, frozen=FROZEN)

    def test_replay_identical(self):
        """SC-021: a recorded journal replayed twice gives identical decisions and hashes."""
        first = sel.replay_selection(self.journal)
        second = sel.replay_selection(json.loads(json.dumps(self.journal)))   # after a JSON round trip
        self.assertEqual(first, second)
        self.assertEqual(first['sha256'], self.journal['decisionSha256'])
        live = sel.select(sel.configure(**journal_configuration()), 'inc', list('abcd'), varied_scorer())
        self.assertEqual(first['decision'], live)
        self.assertEqual(sel.decision_sha256(live, inputs(self.journal)), first['sha256'])
        self.assertTrue(first['decision']['replaced'])     # control: a decision with a winner, not a trivial one

    def test_replay_scores_nothing(self):
        calls = len(self.scorer.calls)
        self.assertEqual(len(self.journal['results']), calls)
        sel.replay_selection(self.journal)
        self.assertEqual(len(self.scorer.calls), calls)

    def test_the_journal_holds_results_seeds_and_frozen_hashes(self):
        journal = self.journal
        self.assertEqual(journal['schema'], sel.JOURNAL_SCHEMA)
        self.assertEqual((journal['seeds'], journal['frozen']), (SEEDS, FROZEN))
        self.assertEqual(journal['configuration']['confirmation_sha256'],
                         sel.slice_digest(items('c', 252)))
        for call, (arms, ids, reps) in zip(journal['results'], self.scorer.calls):
            self.assertEqual((call['arms'], call['items'], call['repetitions']), (list(arms), list(ids), reps))
            self.assertEqual(set(call['outcomes']), set(arms))
        self.assertRegex(sel.journal_sha256(journal), r'^sha256:[0-9a-f]{64}$')
        self.assertEqual(sel.journal_sha256(json.loads(json.dumps(journal))), sel.journal_sha256(journal))

    def test_a_changed_result_changes_or_refuses_the_decision(self):
        tampered = copy.deepcopy(self.journal)
        last = tampered['results'][-1]                     # the confirmation call
        winner = sel.replay_selection(self.journal)['decision']['selected']
        last['outcomes'][winner] = {i: [False] * 3 for i in last['outcomes'][winner]}
        with self.assertRaises(sel.SelectionError) as caught:
            sel.replay_selection(tampered)
        self.assertEqual(caught.exception.code, 'journal-decision-mismatch')
        # With the recorded hash updated, the tampered journal replays to the other decision, deterministically.
        decision = sel.select(sel.configure(**journal_configuration()), 'inc', list('abcd'),
                              lambda arms, its, reps: next(c['outcomes'] for c in tampered['results']
                                                           if c['items'] == [i.id for i in its]))
        tampered['decisionSha256'] = sel.decision_sha256(decision, inputs(tampered))
        self.assertFalse(sel.replay_selection(tampered)['decision']['replaced'])

    def test_refusals(self):
        def changed(edit):
            journal = copy.deepcopy(self.journal)
            edit(journal)
            return journal
        cases = {
            'journal-schema': changed(lambda j: j.update(schema='spec090-selection-journal/v0')),
            'journal-keys': changed(lambda j: j.update(note='extra')),
            'journal-results': changed(lambda j: j.update(results={})),
            'journal-seeds': changed(lambda j: j.update(seeds={'blockOrder': True})),
            'journal-frozen': changed(lambda j: j.update(frozen={'protocol': 'abc'})),
            'journal-configuration': changed(lambda j: j['configuration'].update(seed=1)),
            'journal-mismatch': changed(lambda j: j['results'].pop()),                       # a missing call
        }
        cases['journal-mismatch-extra'] = changed(lambda j: j['results'].append(copy.deepcopy(j['results'][-1])))
        cases['journal-mismatch-order'] = changed(lambda j: j['results'].reverse())
        cases['journal-mismatch-rule'] = changed(lambda j: j['configuration'].update(rule='sysr'))
        for name, journal in cases.items():
            code = name if not name.startswith('journal-mismatch') else 'journal-mismatch'
            with self.subTest(case=name), self.assertRaises(sel.SelectionError) as caught:
                sel.replay_selection(journal)
            self.assertEqual(caught.exception.code, code)
        with self.assertRaises(sel.SelectionError):
            sel.replay_selection({'schema': sel.JOURNAL_SCHEMA})

    def test_the_hash_covers_every_decision_field(self):
        decision = sel.replay_selection(self.journal)['decision']
        key = inputs(self.journal)
        base = sel.decision_sha256(decision, key)
        leaves = list(non_float_leaves(decision))
        self.assertGreater(len(leaves), 20)
        for path in leaves:
            with self.subTest(field=path):
                self.assertNotEqual(sel.decision_sha256(edited(decision, path), key), base)
        changed = copy.deepcopy(decision)
        changed['confirmation']['tests'][0]['pvalue'] += 1e-15    # floats are outside the hash
        self.assertEqual(sel.decision_sha256(changed, key), base)

    def test_the_hash_binds_the_inputs(self):
        """Seeds, frozen hashes and configuration fields that leave the decision unchanged still change its hash."""
        edits = {'frozen': lambda j: j['frozen'].update(protocol='sha256:' + 'c' * 64),
                 'frozen-empty': lambda j: j.update(frozen={}), 'seeds': lambda j: j.update(seeds={}),
                 'power': lambda j: j['configuration'].update(power=0.79)}    # still sized below 252
        for name, edit in edits.items():
            journal = copy.deepcopy(self.journal)
            edit(journal)
            with self.subTest(edit=name), self.assertRaises(sel.SelectionError) as caught:
                sel.replay_selection(journal)
            self.assertEqual(caught.exception.code, 'journal-decision-mismatch')

    def test_racing_test_a_and_several_finalists_replay(self):
        scorer = FakeScorer({}, default=1)      # indistinguishable: racing spends its budget, three finalists
        long = items('c', 300)
        for test, extra in (('a', {'gamma': 0.001}),
                            ('c', {'margin': 0.0, 'target': 0.10, 'confirmation_items': long,
                                   'confirmation_sha256': sel.slice_digest(long), 'cap': 5000})):
            with self.subTest(test=test):
                configuration = journal_configuration(rule='racing', test=test, race_alpha=0.05, race_batch=10,
                                                      challengers=5, elimination_items=items('e', 2000),
                                                      **{'cap': 4500, **extra})
                journal = sel.journal_selection(configuration, 'inc', list('abcde'), scorer, seeds=SEEDS,
                                                frozen=FROZEN)
                replayed = sel.replay_selection(journal)
                self.assertEqual(len(replayed['decision']['elimination']['finalists']), 3)
                self.assertEqual(replayed, sel.replay_selection(json.loads(json.dumps(journal))))

    def test_refusals(self):
        def changed(edit):
            journal = copy.deepcopy(self.journal)
            edit(journal)
            return journal
        cases = {
            'journal-schema': changed(lambda j: j.update(schema='spec090-selection-journal/v0')),
            'journal-keys': changed(lambda j: j.update(note='extra')),
            'journal-results': changed(lambda j: j.update(results={})),
            'journal-seeds': changed(lambda j: j.update(seeds={'blockOrder': True})),
            'journal-frozen': changed(lambda j: j.update(frozen={'protocol': 'abc'})),
            'journal-arms': changed(lambda j: j.update(challengers='abcd')),
            'journal-configuration': changed(lambda j: j['configuration'].update(seed=1)),
        }
        malformed = {'missing-cap': lambda c: c.pop('cap'), 'string-count': lambda c: c.update(challengers='4'),
                     'boolean-margin': lambda c: c.update(margin=True), 'not-a-mapping': None}
        for name, edit in malformed.items():
            cases[f'journal-configuration-{name}'] = changed(
                (lambda j: j.update(configuration=[])) if edit is None else (lambda j, e=edit: e(j['configuration'])))
        mismatches = {
            'missing': lambda j: j['results'].pop(),
            'extra': lambda j: j['results'].append(copy.deepcopy(j['results'][-1])),
            'order': lambda j: j['results'].reverse(),
            'rule': lambda j: j['configuration'].update(rule='sysr'),
            'float-repetitions': lambda j: j['results'][0].update(repetitions=3.0),
            'extra-arm': lambda j: j['results'][0]['outcomes'].update(zz={}),
            'extra-item': lambda j: j['results'][0]['outcomes']['inc'].update(zz=[True, True, True]),
        }
        for name, edit in mismatches.items():
            cases[f'journal-mismatch-{name}'] = changed(edit)
        for name, journal in cases.items():
            code = next(c for c in ('journal-mismatch', 'journal-configuration') if name.startswith(c)) \
                if name.startswith(('journal-mismatch', 'journal-configuration')) else name
            with self.subTest(case=name), self.assertRaises(sel.SelectionError) as caught:
                sel.replay_selection(journal)
            self.assertEqual(caught.exception.code, code)
        with self.assertRaises(sel.SelectionError):
            sel.replay_selection({'schema': sel.JOURNAL_SCHEMA})

    def test_recording_checks_shapes_and_arguments(self):
        def missing(arms, items_, repetitions):
            return {arm: {i.id: [True] * repetitions for i in items_} for arm in arms[:-1]}
        with self.assertRaises(sel.SelectionError) as caught:
            sel.journal_selection(journal_configuration(), 'inc', list('abcd'), missing, seeds=SEEDS, frozen=FROZEN)
        self.assertEqual(caught.exception.code, 'evaluation-shape')
        def short(arms, items_, repetitions):
            return {arm: {i.id: [True] for i in items_} for arm in arms}
        with self.assertRaises(sel.SelectionError) as caught:
            sel.journal_selection(journal_configuration(), 'inc', list('abcd'), short, seeds=SEEDS, frozen=FROZEN)
        self.assertEqual(caught.exception.code, 'evaluation-shape')
        refusals = {'journal-seeds': dict(seeds={'s': 1.5}),
                    'journal-configuration': dict(configuration={**journal_configuration(), 'unknown': 1})}
        for code, override in refusals.items():
            arguments = dict(configuration=journal_configuration(), seeds=SEEDS, frozen=FROZEN, **{})
            arguments.update(override)
            with self.subTest(code=code), self.assertRaises(sel.SelectionError) as caught:
                sel.journal_selection(arguments['configuration'], 'inc', list('abcd'), varied_scorer(),
                                      seeds=arguments['seeds'], frozen=arguments['frozen'])
            self.assertEqual(caught.exception.code, code)
        bad_items = journal_configuration(elimination_items=['e0', 'e1'])
        with self.assertRaises(sel.SelectionError) as caught:
            sel.journal_selection(bad_items, 'inc', list('abcd'), varied_scorer(), seeds=SEEDS, frozen=FROZEN)
        self.assertEqual(caught.exception.code, 'journal-configuration')
        # Sizing refusals keep their own codes.
        with self.assertRaises(stats.SizingError) as caught:
            sel.journal_selection(journal_configuration(cap=100), 'inc', list('abcd'), varied_scorer(), seeds=SEEDS,
                                  frozen=FROZEN)
        self.assertEqual(caught.exception.code, 'cap-below-confirmation-slice')

    def test_a_journal_is_replayed_before_it_is_returned(self):
        refusal = sel.SelectionError('journal-mismatch', 'planted')
        with mock.patch.object(sel, 'replay_selection', side_effect=refusal), self.assertRaises(sel.SelectionError):
            sel.journal_selection(journal_configuration(), 'inc', list('abcd'), varied_scorer(), seeds=SEEDS,
                                  frozen=FROZEN)

    def test_a_one_shot_iterable_of_challengers_is_recorded_once(self):
        journal = sel.journal_selection(journal_configuration(), 'inc', iter('abcd'), varied_scorer(), seeds=SEEDS,
                                        frozen=FROZEN)
        self.assertEqual(journal['challengers'], list('abcd'))
        self.assertEqual(journal, self.journal)


# --- T014: optimizers call the paired selection (REQ-019) ---------------------------------------------------------

STRONG = 'PASS:DEV-01 STRONG\n'
CANDIDATE_BODIES = ('PASS:ALL\n', STRONG, 'PASS:none\n')


def sel_sha(body):
    from agent_braid.lightning_resources import sha256_text
    return sha256_text(body)


def slice_vectors(body, case_ids, reps):
    """Development cases pass when ``PASS:`` names them (``ALL`` for every one); selection slice prompts (E*, C*)
    pass only for a body marked ``STRONG``, so the minibatch favours ``PASS:ALL`` and the paired slices ``STRONG``."""
    token = body.split('PASS:', 1)[1].split()[0] if 'PASS:' in body else ''
    passing = set(token.split(','))
    return [{'caseId': c, 'host': 'claude-code', 'schemaValid': True, 'reasons': [], 'refusal': None,
             'd4FirstAttempt': ('STRONG' in body) if c[0] in 'EC' else (token == 'ALL' or c in passing)}
            for c in case_ids for _ in range(reps)]


def unique_results(vector_fn):
    """``lightning_fakes.results`` with a fresh attempt id per record: a round re-scores an arm on the same
    synchronized slice, which the fake's content-derived ids would repeat (a real runner's ids are unique)."""
    import uuid
    from tests import lightning_fakes as fakes
    inner = fakes.results(vector_fn)

    def evaluator(body, case_ids, reps):
        return [{**record, 'attemptId': 'a' + uuid.uuid4().hex[:20]} for record in inner(body, case_ids, reps)]
    return evaluator


def optimizer_selection(**overrides):
    """A small, validly sized paired selection over slices E0..E19 and C0..C5 (sized minimum: 3 prompts)."""
    confirmation = items('C', 6)
    values = dict(rule='racing', test='b', elimination_items=items('E', 20), confirmation_items=confirmation,
                  confirmation_sha256=sel.slice_digest(confirmation), discordance=1.0, discordance_upper=1.0,
                  family_alpha=ALPHA, power=POWER, margin=0.0, target=0.9, max_candidates=10,
                  max_challengers=MAX_CHALLENGERS, cost_ratio=1, rho=0.5, cap=132, race_alpha=0.25, race_batch=2)
    values.update(overrides)
    return values


class OptimizerRuns:
    """One GEPA or APO run with a fake optimizer proposing ``CANDIDATE_BODIES`` and synthetic slice rewards."""

    def __init__(self, test, kind, selection=None, bodies=CANDIDATE_BODIES, hosts=('claude-code',), home=None):
        import tempfile
        from pathlib import Path
        from agent_braid import lightning_config as config_mod
        self.kind, self.selection, self.bodies = kind, selection, list(bodies)
        if home is None:
            tmp = tempfile.TemporaryDirectory()
            test.addCleanup(tmp.cleanup)
            home = Path(tmp.name).resolve() / 'home'
        self.home = home
        algo = {'name': kind, 'rounds': 3, 'minibatch': 5}
        if kind == 'apo':
            algo.update(beamWidth=1, branchFactor=3)
        self.config = config_mod.build({'rollout': {'repetitions': 3, 'hosts': list(hosts)},
                                        'budget': {'maxRollouts': 400}, 'algorithm': algo})

    def algorithm(self, transport=None, evaluator=None):
        from agent_braid import lightning_apo as apo
        from agent_braid import lightning_gepa as gepa
        from agent_braid import lightning_runner as runner
        from agent_braid.lightning_algorithm import development_cases
        from tests import lightning_fakes as fakes
        if transport is None:   # APO asks for one critique, then one edit per branch
            pending = (['be stronger'] if self.kind == 'apo' else []) + list(self.bodies)
            transport = lambda _text: pending.pop(0) if pending else ''
        channel = runner.OptimizerChannel('claude-code', transport=transport, fake=True)
        cases = [c['id'] for c in development_cases()]
        options = {'evaluator': evaluator or unique_results(slice_vectors), 'optimizer': channel,
                   'seed_vectors': slice_vectors('PASS:DEV-01,DEV-02,DEV-03', cases, 3), 'scorer': fakes.scorer,
                   'selection': self.selection}
        return apo.APO(**options) if self.kind == 'apo' else gepa.GEPA(**options, rng_seed=7)

    def run(self, run_id='run'):
        return self.algorithm().run(self.home, self.config, run_id=run_id)


class OptimizerSelectionTests(unittest.TestCase):
    def test_spec072_runs_are_unchanged_without_a_selection(self):
        """Without ``selection`` neither optimizer reads the selection module: same summary keys and choices."""
        for kind in ('gepa', 'apo'):
            with self.subTest(kind=kind), mock.patch.object(sel, 'session_selection',
                                                            side_effect=AssertionError('called')):
                summary = OptimizerRuns(self, kind).run()
                self.assertNotIn('selection', summary)
                self.assertEqual(summary['bestSha256'], sel_sha('PASS:ALL\n'))

    def test_the_selection_replays_with_the_run(self):
        from agent_braid import lightning_algorithm as algorithm
        for kind in ('gepa', 'apo'):
            with self.subTest(kind=kind):
                runs = OptimizerRuns(self, kind, selection=optimizer_selection())
                summary = runs.run(run_id=kind)
                def refuse(*_args):
                    raise AssertionError('replay must not call the optimizer or the evaluator')
                replayed = algorithm.replay(runs.home, kind, runs.algorithm(transport=refuse, evaluator=refuse),
                                            runs.config)
                self.assertEqual((replayed['selectionsMatch'], replayed['resultsMatch']), (True, True))
                self.assertEqual(replayed['bestSha256'], summary['bestSha256'])

    def test_generation_stops_at_the_od7_maximum(self):
        for kind in ('gepa', 'apo'):
            with self.subTest(kind=kind):
                summary = OptimizerRuns(self, kind, selection=optimizer_selection(max_candidates=2)).run()
                children = ([r['child'] for r in summary['rounds'] if r['child']] if kind == 'gepa'
                            else [c for r in summary['rounds'] for c in r['children']])
                self.assertEqual(len(children), 2 if kind == 'gepa' else 1)   # APO: seed + 1 child fill a round
                self.assertIsNone(summary['refusal'])

    def test_refusals(self):
        with self.assertRaises(sel.SelectionError) as caught:
            OptimizerRuns(self, 'gepa', selection={**optimizer_selection(), 'challengers': 3}).algorithm()
        self.assertEqual(caught.exception.code, 'optimizer-selection')
        with self.assertRaises(stats.SizingError):          # checked before any rollout
            OptimizerRuns(self, 'apo', selection=optimizer_selection(cap=50)).algorithm()
        from agent_braid import lightning_runner as runner
        runs = OptimizerRuns(self, 'gepa', selection=optimizer_selection(), hosts=('claude-code', 'opencode'))
        with self.assertRaises(runner.RunnerError) as caught:
            runs.run()
        self.assertEqual(caught.exception.code, 'selection-hosts')

    def test_a_quota_stop_inside_the_selection_selects_nothing_and_resumes(self):
        """No fallback to the optimizer's own ranking; a resume finishes the same selection."""
        from agent_braid import lightning_runner as runner
        from tests import lightning_fakes as fakes
        for kind in ('gepa', 'apo'):
            with self.subTest(kind=kind):
                whole = OptimizerRuns(self, kind, selection=optimizer_selection()).run(run_id='whole')
                runs = OptimizerRuns(self, kind, selection=optimizer_selection())
                inner = unique_results(slice_vectors)

                def quota(body, case_ids, reps):
                    if case_ids[0].startswith('C'):
                        raise runner.RunnerError('quota', 'weekly-stop')
                    return inner(body, case_ids, reps)
                stopped = runs.algorithm(evaluator=quota).run(runs.home, runs.config, run_id='cut')
                self.assertIsNone(stopped['bestSha256'])
                self.assertEqual((stopped['selection']['refused'], stopped['stop']),
                                 ('optimizer-run-stopped', 'weekly-stop'))
                resumed = runs.algorithm(transport=lambda _t: '').run(runs.home, runs.config, run_id='cut',
                                                                      resume=True)
                self.assertEqual(resumed['bestSha256'], whole['bestSha256'])
                self.assertEqual(resumed['selection']['decisionSha256'], whole['selection']['decisionSha256'])

    def test_a_search_stop_still_selects_and_a_blocking_stop_does_not(self):
        from agent_braid import lightning_config as config_mod
        from agent_braid import lightning_runner as runner
        runs = OptimizerRuns(self, 'apo', selection=optimizer_selection())
        runs.config = config_mod.build({**{k: runs.config[k] for k in ('rollout', 'algorithm')},
                                        'budget': {'maxRollouts': 400, 'maxOptimizerCalls': 4}})
        summary = runs.run()
        self.assertEqual(summary['stop'], 'optimizer-cap')
        self.assertEqual(summary['bestSha256'], sel_sha(STRONG))
        for kind in ('gepa', 'apo'):        # a quota stop on the first call: no candidate, and no seed either
            with self.subTest(kind=kind):
                runs = OptimizerRuns(self, kind, selection=optimizer_selection())
                def stop(_text):
                    raise runner.RunnerError('quota', 'weekly-stop')
                summary = runs.algorithm(transport=stop).run(runs.home, runs.config, run_id='q')
                self.assertEqual((summary['bestSha256'], summary['selection']['refused']), (None, 'run-stopped'))

    def test_a_selection_refusal_is_a_run_refusal(self):
        selection = optimizer_selection()
        runs = OptimizerRuns(self, 'gepa', selection=selection)
        algo = runs.algorithm()
        algo.selection = {**selection, 'elimination_items': items('E', 2)}   # bypass the pre-run check
        summary = algo.run(runs.home, runs.config, run_id='r')
        self.assertIsNone(summary['bestSha256'])
        self.assertEqual((summary['stop'], summary['refusal']), ('refused', 'selection-elimination-slice-too-small'))
        # The refusal is bound in the journal: a replay without the selection diverges although no selection
        # evaluation was left unused.
        from agent_braid import lightning_algorithm as algorithm
        def refuse(*_args):
            raise AssertionError('replay must not call the optimizer or the evaluator')
        plain = OptimizerRuns(self, 'gepa', home=runs.home)
        from agent_braid import lightning_runner as runner
        with self.assertRaises(runner.RunnerError) as caught:    # the plain replay outruns the journal
            algorithm.replay(runs.home, 'r', plain.algorithm(transport=refuse, evaluator=refuse), runs.config)
        self.assertEqual(caught.exception.code, 'replay-incomplete')

    def test_every_candidate_count_is_checked_before_any_rollout(self):
        """Halving's elimination capacity grows as candidates fall: a slice that serves 10 may not serve 3."""
        selection = optimizer_selection(rule='halving', race_alpha=None, race_batch=None, cap=169)
        sel.configure(**{**selection, 'challengers': 10})            # fits at the OD-7 maximum
        with self.assertRaises(stats.SizingError) as caught:
            OptimizerRuns(self, 'gepa', selection=selection).algorithm()
        self.assertEqual(caught.exception.code, 'elimination-slice-too-small')

    def test_a_replay_without_the_selection_diverges(self):
        from agent_braid import lightning_algorithm as algorithm
        for kind in ('gepa', 'apo'):
            with self.subTest(kind=kind):
                runs = OptimizerRuns(self, kind, selection=optimizer_selection())
                runs.run(run_id=kind)
                plain = OptimizerRuns(self, kind, home=runs.home)
                def refuse(*_args):
                    raise AssertionError('replay must not call the optimizer or the evaluator')
                replayed = algorithm.replay(runs.home, kind, plain.algorithm(transport=refuse, evaluator=refuse),
                                            runs.config)
                self.assertFalse(replayed['selectionsMatch'])
                self.assertTrue(replayed['diverged'])

    def test_the_run_journal_binds_the_selection(self):
        """Same evaluations, other selection parameters: replay diverges and resume refuses (mutation control)."""
        from agent_braid import lightning_algorithm as algorithm
        from agent_braid import lightning_store as store_mod
        def refuse(*_args):
            raise AssertionError('replay must not call the optimizer or the evaluator')
        for kind in ('gepa', 'apo'):
            with self.subTest(kind=kind):
                runs = OptimizerRuns(self, kind, selection=optimizer_selection())
                summary = runs.run(run_id=kind)
                entries = [e for e in store_mod.RunStore(runs.home, kind).read_journal() if e['kind'] == 'selection']
                self.assertGreater(len(entries), 1)             # each round's elimination, then the final selection
                self.assertTrue(all(e['refused'] is None for e in entries))
                self.assertEqual(entries[-1], {'kind': 'selection', 'refused': None,
                                               'inputsSha256': summary['selection']['inputsSha256'][7:],
                                               'decisionSha256': summary['selection']['decisionSha256'][7:],
                                               'journalSha256': summary['selection']['journalSha256'][7:]})
                other = OptimizerRuns(self, kind, selection=optimizer_selection(power=0.79), home=runs.home)
                replayed = algorithm.replay(runs.home, kind, other.algorithm(transport=refuse, evaluator=refuse),
                                            runs.config)
                self.assertTrue(replayed['diverged'])          # the evaluations alone would have matched
                same = algorithm.replay(runs.home, kind, runs.algorithm(transport=refuse, evaluator=refuse),
                                        runs.config)
                self.assertFalse(same['diverged'])
                resumed = other.algorithm(transport=refuse, evaluator=refuse).run(runs.home, runs.config,
                                                                                 run_id=kind, resume=True)
                self.assertEqual((resumed['refusal'], resumed['bestSha256']), ('resume-diverged', None))
                again = runs.algorithm(transport=refuse, evaluator=refuse).run(runs.home, runs.config, run_id=kind,
                                                                               resume=True)
                self.assertEqual(again['bestSha256'], summary['bestSha256'])
                after = [e for e in store_mod.RunStore(runs.home, kind).read_journal() if e['kind'] == 'selection']
                self.assertEqual(after, entries)               # a resume records nothing again

    def test_a_resumable_stop_records_no_selection_until_the_resume(self):
        from agent_braid import lightning_runner as runner
        from agent_braid import lightning_store as store_mod
        from tests import lightning_fakes as fakes
        runs = OptimizerRuns(self, 'gepa', selection=optimizer_selection())
        inner = unique_results(slice_vectors)
        def quota(body, case_ids, reps):
            if case_ids[0].startswith('C'):
                raise runner.RunnerError('quota', 'weekly-stop')
            return inner(body, case_ids, reps)
        runs.algorithm(evaluator=quota).run(runs.home, runs.config, run_id='cut')
        def kinds():
            return [e['kind'] for e in store_mod.RunStore(runs.home, 'cut').read_journal()]
        rounds = kinds().count('selection')               # the rounds' eliminations, not the cut final selection
        runs.algorithm(transport=lambda _t: '').run(runs.home, runs.config, run_id='cut', resume=True)
        self.assertEqual(kinds().count('selection'), rounds + 1)

    def test_the_run_budget_must_hold_the_selection_cap(self):
        from agent_braid import lightning_config as config_mod
        from agent_braid import lightning_runner as runner
        runs = OptimizerRuns(self, 'gepa', selection=optimizer_selection())
        runs.config = config_mod.build({**{k: runs.config[k] for k in ('rollout', 'algorithm')},
                                        'budget': {'maxRollouts': 131}})
        with self.assertRaises(runner.RunnerError) as caught:
            runs.run()
        self.assertEqual(caught.exception.code, 'selection-budget')

    def test_no_candidate_keeps_the_seed(self):
        summary = OptimizerRuns(self, 'gepa', selection=optimizer_selection(), bodies=('',) * 3).run()
        self.assertEqual(summary['selection'], {'selected': summary['seedSha256'], 'replaced': False,
                                                'refused': None, 'candidates': 0})
        self.assertEqual(summary['bestSha256'], summary['seedSha256'])



# --- T011: audit set (REQ-012, REQ-027, REQ-036) ------------------------------------------------------------------

AUDIT_SIZE = 128   # OD-5 as recorded at T001; the module takes it as a parameter


def audit_items(count=AUDIT_SIZE):
    return [sel.Item(f'A{i}', f'audit prompt number {i}', f'fp-A{i}') for i in range(count)]


def audit(count=AUDIT_SIZE):
    rows = audit_items(count)
    return sel.freeze_audit(rows, size=count, sha256=sel.slice_digest(rows))


def audited_journal(scorer=None, arms='abcd', **overrides):
    configuration = journal_configuration(**{'audit_guard': audit().guard(), 'challengers': len(arms), **overrides})
    return sel.journal_selection(configuration, 'inc', list(arms), scorer or varied_scorer(), seeds=SEEDS,
                                 frozen=FROZEN)


class AuditTests(unittest.TestCase):
    def test_audit_never_selected(self):
        """SC-016: no audit item identifier, fingerprint or text appears in any selection input or result."""
        journal = audited_journal()
        text = json.dumps(journal)
        for item in audit().items:
            for value in (f'"{item.id}"', item.fingerprint, item.text):
                self.assertNotIn(value, text)
        scored_ids = {i for call in journal['results'] for i in call['items']}
        self.assertFalse(scored_ids & {i.id for i in audit().items})
        self.assertEqual(sel.replay_selection(journal)['sha256'], journal['decisionSha256'])

    def test_selection_rejects_audit_items(self):
        """SC-032: a selection given an audit item, by identifier, fingerprint or normalized text, is refused."""
        guard = audit().guard()
        fresh = sel.Item('x0', 'a prompt in neither slice', 'fp-x0')
        shared = {'id': dataclasses.replace(fresh, id='A3'),
                  'fingerprint': dataclasses.replace(fresh, fingerprint='fp-A3'),
                  'text': dataclasses.replace(fresh, text='AUDIT prompt, number 3.')}
        for key, item in shared.items():
            for slot in ('elimination_items', 'confirmation_items'):
                values = ({'elimination_items': [item] + items('e', 399, start=1)} if slot == 'elimination_items'
                          else {'confirmation_items': [item] + items('c', 251, start=1)})
                with self.subTest(key=key, slot=slot), self.assertRaises(sel.SelectionError) as caught:
                    sel.configure(**journal_configuration(audit_guard=guard, **values))
                self.assertEqual(caught.exception.code, 'audit-item-in-selection')
        sel.configure(**journal_configuration(audit_guard=guard))      # control: disjoint slices pass
        with self.assertRaises(sel.SelectionError):
            sel.configure(**journal_configuration(audit_guard=['abc']))

    def test_audit_once_per_winner(self):
        """SC-041: a second scoring of the same winner, or an audit result passed to a choice, is refused."""
        journal = audited_journal()
        ledger = sel.AuditLedger()
        scorer = varied_scorer()
        report = sel.score_audit(audit(), journal, scorer, alpha=0.05, ledger=ledger)
        with self.assertRaises(sel.SelectionError) as caught:
            sel.score_audit(audit(), journal, scorer, alpha=0.05, ledger=ledger)
        self.assertEqual(caught.exception.code, 'audit-already-scored')
        stored = sel.AuditLedger([report.to_dict()])                   # also across processes, from stored reports
        with self.assertRaises(sel.SelectionError):
            sel.score_audit(audit(), journal, scorer, alpha=0.05, ledger=stored)
        for passed in (report, report.to_dict()):
            with self.subTest(form=type(passed).__name__):
                with self.assertRaises(sel.SelectionError) as caught:
                    sel.journal_selection(journal_configuration(), 'inc', list('abcd'), varied_scorer(),
                                          seeds=SEEDS, frozen={**FROZEN, 'audit': passed})
                self.assertEqual(caught.exception.code, 'audit-result-input')
                with self.assertRaises(sel.SelectionError) as caught:
                    sel.journal_selection({**journal_configuration(), 'target': passed}, 'inc', list('abcd'),
                                          varied_scorer(), seeds=SEEDS, frozen=FROZEN)
                self.assertEqual(caught.exception.code, 'audit-result-input')
                with self.assertRaises(sel.SelectionError) as caught:
                    sel.configure(**journal_configuration(discordance=passed))
                self.assertEqual(caught.exception.code, 'audit-result-input')

    def test_the_report_scores_the_winner_and_its_incumbent_with_exact_intervals(self):
        journal = audited_journal()
        decision = sel.replay_selection(journal)['decision']
        self.assertTrue(decision['replaced'])
        scorer = FakeScorer({'inc': lambda i: 1 if int(i[1:]) % 2 else 2, decision['selected']: 3})
        report = sel.score_audit(audit(), journal, scorer, alpha=0.05, ledger=sel.AuditLedger()).to_dict()
        self.assertEqual(scorer.calls, [((decision['selected'], 'inc'), tuple(i.id for i in audit().items), 3)])
        self.assertEqual((report['selected'], report['incumbent'], report['prompts']),
                         (decision['selected'], 'inc', 128))
        winner, incumbent = report['arms'][decision['selected']], report['arms']['inc']
        self.assertEqual((winner['passing'], incumbent['passing']), (128, 64))
        self.assertEqual(incumbent['interval'], [stats.clopper_pearson_lower(64, 128, 0.025),
                                                 stats.clopper_pearson_upper(64, 128, 0.025)])
        self.assertEqual(winner['interval'][1], 1.0)
        self.assertEqual(report['journalSha256'], sel.journal_sha256(journal))
        self.assertEqual(report['rollouts'], 2 * 128 * 3)

    def test_a_kept_incumbent_is_scored_alone(self):
        journal = audited_journal(scorer=FakeScorer({}, default=1), arms='a')
        report = sel.score_audit(audit(), journal, FakeScorer({}), alpha=0.05, ledger=sel.AuditLedger()).to_dict()
        self.assertEqual((report['selected'], report['incumbent'], list(report['arms'])), ('inc', None, ['inc']))
        self.assertEqual(report['rollouts'], 128 * 3)

    def test_freeze_and_disjointness_checks(self):
        rows = audit_items()
        with self.assertRaises(sel.SelectionError) as caught:
            sel.freeze_audit(rows[:64], size=AUDIT_SIZE, sha256=sel.slice_digest(rows[:64]))
        self.assertEqual(caught.exception.code, 'audit-size')
        with self.assertRaises(sel.SelectionError) as caught:
            sel.freeze_audit(rows, size=AUDIT_SIZE, sha256=sel.slice_digest(rows[::-1]))
        self.assertEqual(caught.exception.code, 'audit-not-frozen')
        with self.assertRaises(sel.SelectionError) as caught:
            duplicated = rows[:-1] + [dataclasses.replace(rows[0], id='A-new')]
            sel.freeze_audit(duplicated, size=AUDIT_SIZE, sha256=sel.slice_digest(duplicated))
        self.assertEqual(caught.exception.code, 'duplicate-item')
        frozen = audit()
        sel.check_disjoint_from_audit(frozen, development=items('d', 10), heldOut=items('h', 100))
        for name, overlap in (('development', [rows[5]]), ('heldOut', [dataclasses.replace(rows[6], id='h0')]),
                              ('reserve', [sel.Item('r0', 'Audit prompt number 7', 'fp-r0')])):
            with self.subTest(name=name), self.assertRaises(sel.SelectionError) as caught:
                sel.check_disjoint_from_audit(frozen, **{name: overlap})
            self.assertEqual(caught.exception.code, 'audit-overlap')
        # Only a selection configured with this audit's guard is scored: an unguarded one, which could have read
        # audit items, is refused, and so is one guarded by another audit set.
        leaky = sel.journal_selection(journal_configuration(elimination_items=items('e', 399) + [rows[0]]),
                                      'inc', list('abcd'), varied_scorer(), seeds=SEEDS, frozen=FROZEN)
        other = audit(64)
        for journal in (leaky, audited_journal(arms='abcd', audit_guard=other.guard())):
            with self.assertRaises(sel.SelectionError) as caught:
                sel.score_audit(frozen, journal, varied_scorer(), alpha=0.05, ledger=sel.AuditLedger())
            self.assertEqual(caught.exception.code, 'audit-guard')
        with self.assertRaises(sel.SelectionError) as caught:
            sel.freeze_audit([], size=0, sha256=sel.slice_digest([]))
        self.assertEqual(caught.exception.code, 'audit-size')
        with self.assertRaises(sel.SelectionError) as caught:
            sel.AuditSet(tuple(rows), 'sha256:' + '0' * 64)     # a hand-built set cannot carry another identity
        self.assertEqual(caught.exception.code, 'audit-not-frozen')
        with self.assertRaises(sel.SelectionError) as caught:
            sel.configure(**journal_configuration(audit_guard=[]))
        self.assertEqual(caught.exception.code, 'audit-guard')


    def test_an_arm_is_scored_once_per_audit_set_whatever_its_role(self):
        ledger = sel.AuditLedger()
        frozen = audit()
        kept = audited_journal(scorer=FakeScorer({}, default=1), arms='a')            # inc kept
        sel.score_audit(frozen, kept, FakeScorer({}), alpha=0.05, ledger=ledger)
        replaced = audited_journal()                                                    # a winner replaces inc
        winner = sel.replay_selection(replaced)['decision']['selected']
        scorer = FakeScorer({})
        report = sel.score_audit(frozen, replaced, scorer, alpha=0.05, ledger=ledger).to_dict()
        self.assertEqual([arms for arms, _, _ in scorer.calls], [(winner,)])           # inc is not scored again
        self.assertTrue(report['incumbentScoredEarlier'])
        self.assertEqual(list(report['arms']), [winner])
        # The same items reordered and refrozen are the same audit set.
        rows = audit_items()[::-1]
        reordered = sel.freeze_audit(rows, size=AUDIT_SIZE, sha256=sel.slice_digest(rows))
        self.assertEqual(reordered.identity, frozen.identity)
        with self.assertRaises(sel.SelectionError) as caught:
            sel.score_audit(reordered, replaced, FakeScorer({}), alpha=0.05, ledger=ledger)
        self.assertEqual(caught.exception.code, 'audit-already-scored')

    def test_a_failed_scoring_still_counts(self):
        """The reservation is recorded before any rollout: an attempt that fails after scoring is not repeated."""
        ledger = sel.AuditLedger()
        def broken(arms, items_, repetitions):
            return {arm: {i.id: [True] for i in items_} for arm in arms}
        journal = audited_journal()
        with self.assertRaises(sel.SelectionError) as caught:
            sel.score_audit(audit(), journal, broken, alpha=0.05, ledger=ledger)
        self.assertEqual(caught.exception.code, 'evaluation-shape')
        with self.assertRaises(sel.SelectionError) as caught:
            sel.score_audit(audit(), journal, varied_scorer(), alpha=0.05, ledger=sel.AuditLedger(ledger.records))
        self.assertEqual(caught.exception.code, 'audit-already-scored')
        with self.assertRaises(sel.SelectionError) as caught:
            sel.AuditLedger([{'schema': sel.AUDIT_REPORT_SCHEMA}])
        self.assertEqual(caught.exception.code, 'audit-ledger')

    def test_the_interval_has_the_od5_width(self):
        """At 109 of 128 passing, the exact 95 % interval is about 0.78 to 0.91 (OD-5 evidence)."""
        journal = audited_journal()
        winner = sel.replay_selection(journal)['decision']['selected']
        scorer = FakeScorer({winner: lambda i: 3 if int(i[1:]) < 109 else 0, 'inc': 0})
        arm = sel.score_audit(audit(), journal, scorer, alpha=0.05, ledger=sel.AuditLedger()).to_dict()['arms'][winner]
        self.assertEqual(arm['passing'], 109)
        self.assertAlmostEqual(arm['interval'][0], 0.7779, places=4)
        self.assertAlmostEqual(arm['interval'][1], 0.9082, places=4)



# --- SC-024 rounds: elimination without an incumbent (owner decision of 2026-11-29) -------------------------------

class RoundEliminationTests(unittest.TestCase):
    def test_elimination_without_an_incumbent_ranks_on_the_same_items(self):
        cfg = config(challengers=3)
        scorer = FakeScorer({'a': 1, 'b': 3, 'c': 2})
        result = sel.eliminate(cfg, None, ['a', 'b', 'c'], scorer)
        self.assertEqual(result['finalists'], ['b'])
        for arms, ids, _ in scorer.calls:
            self.assertNotIn('inc', arms)
        self.assertEqual(scorer.calls[0][0], ('a', 'b', 'c'))
        with self.assertRaises(sel.SelectionError):
            sel.confirm(cfg, None, ['b'], scorer)                 # the replacement test needs an incumbent

    def test_racing_without_an_incumbent_stays_inside_its_slice(self):
        # The budget affords 246 prompts to two arms; the slice holds 200, between the configured capacity (164)
        # and that, so only the slice bound keeps the round inside it.
        cfg = config(rule='racing', challengers=2, race_alpha=0.05, race_batch=10, cap=4500,
                     elimination_items=items('e', 200))
        result = sel.eliminate(cfg, None, ['a', 'b'], FakeScorer({}, default=1))   # indistinguishable
        self.assertEqual((result['stop'], result['prompts']), ('slice-exhausted', 200))

    def test_an_elimination_journal_replays_and_is_never_audited(self):
        journal = sel.journal_selection(journal_configuration(challengers=3), None, ['a', 'b', 'c'],
                                        FakeScorer({'a': 1, 'b': 3, 'c': 2}), seeds=SEEDS, frozen=FROZEN,
                                        confirm=False)
        self.assertEqual(journal['schema'], sel.ELIMINATION_SCHEMA)
        replayed = sel.replay_selection(json.loads(json.dumps(journal)))
        self.assertEqual(replayed['sha256'], journal['decisionSha256'])
        self.assertEqual(replayed['decision']['elimination']['finalists'], ['b'])
        self.assertNotIn('confirmation', replayed['decision'])
        key = sel.inputs_sha256(journal['configuration'], None, journal['challengers'], journal['seeds'],
                                journal['frozen'])
        for path in non_float_leaves(replayed['decision']):
            if path == ('incumbent',):
                continue                                    # always None for an elimination
            with self.subTest(field=path):
                self.assertNotEqual(sel.decision_sha256(edited(replayed['decision'], path), key), replayed['sha256'])
        for schema, incumbent in ((sel.JOURNAL_SCHEMA, None), (sel.ELIMINATION_SCHEMA, 'inc')):
            with self.subTest(schema=schema), self.assertRaises(sel.SelectionError):
                sel.replay_selection({**journal, 'schema': schema, 'incumbent': incumbent})
        with self.assertRaises(sel.SelectionError):
            sel.journal_selection(journal_configuration(challengers=3), 'inc', ['a', 'b', 'c'],
                                  FakeScorer({}), seeds=SEEDS, frozen=FROZEN, confirm=False)
        guarded = sel.journal_selection(journal_configuration(challengers=3, audit_guard=audit().guard()), None,
                                        ['a', 'b', 'c'], FakeScorer({'b': 3}), seeds=SEEDS, frozen=FROZEN,
                                        confirm=False)
        with self.assertRaises(sel.SelectionError) as caught:
            sel.score_audit(audit(), guarded, FakeScorer({}), alpha=0.05, ledger=sel.AuditLedger())
        self.assertEqual(caught.exception.code, 'journal-schema')

    def test_a_round_needs_two_candidates_before_any_rollout(self):
        from agent_braid import lightning_runner as runner
        with self.assertRaises(runner.RunnerError) as caught:
            OptimizerRuns(self, 'gepa', selection=optimizer_selection(max_candidates=1)).run()
        self.assertEqual(caught.exception.code, 'selection-round-size')


    def test_a_search_stop_mid_round_still_lets_the_round_compete(self):
        """APO with the optimizer-call cap reached after two edits: the round's children still compete."""
        from agent_braid import lightning_config as config_mod
        runs = OptimizerRuns(self, 'apo', selection=optimizer_selection(), bodies=(STRONG, 'PASS:ALL\n', 'PASS:none\n'))
        runs.config = config_mod.build({**{k: runs.config[k] for k in ('rollout', 'algorithm')},
                                        'budget': {'maxRollouts': 400, 'maxOptimizerCalls': 3}})
        summary = runs.run()
        self.assertEqual(summary['stop'], 'optimizer-cap')
        self.assertEqual(summary['rounds'][0]['children'], [sel_sha(STRONG), sel_sha('PASS:ALL\n')])
        self.assertEqual((summary['bestSha256'], summary['refusal']), (sel_sha(STRONG), None))

    def test_the_run_budget_holds_every_round_and_the_final_selection(self):
        from agent_braid import lightning_config as config_mod
        from agent_braid import lightning_runner as runner
        selection = optimizer_selection()
        needed = selection['cap'] + 3 * sel.round_budget(selection)      # 3 rounds
        self.assertEqual(sel.round_budget(selection), selection['cap'] - 4 * 6 * 3)
        for budget, refused in ((needed - 1, True), (needed, False)):
            runs = OptimizerRuns(self, 'gepa', selection=selection)
            runs.config = config_mod.build({**{k: runs.config[k] for k in ('rollout', 'algorithm')},
                                            'budget': {'maxRollouts': budget}})
            with self.subTest(budget=budget):
                if refused:
                    with self.assertRaises(runner.RunnerError) as caught:
                        runs.run()
                    self.assertEqual(caught.exception.code, 'selection-budget')
                else:
                    self.assertEqual(runs.run()['bestSha256'], sel_sha(STRONG))


class StubStore:
    def __init__(self):
        self.entries = []

    def read_journal(self):
        return list(self.entries)

    def append_journal(self, entry):
        self.entries.append(entry)


class StubSession:
    """The Session surface the selection uses: budget, rollouts, stop and refusal, replay, store, evaluate."""

    def __init__(self, max_rollouts, rollouts=0, evaluate=None):
        self.budget, self.rollouts = {'maxRollouts': max_rollouts}, rollouts
        self.stop = self.refusal = None
        self.replay, self.store = False, StubStore()
        self.evaluate = evaluate or self.over_budget

    def over_budget(self, body, case_ids, reps):
        self.stop = 'unit-cap'             # as Session.evaluate does when the rollout cap is reached
        return None


class SessionStopTests(unittest.TestCase):
    CANDIDATES = [('a' * 64, 'PASS:none\n'), ('b' * 64, STRONG)]

    def test_a_round_that_would_eat_the_final_reserve_is_not_run(self):
        selection = optimizer_selection()
        reserve = sel.round_budget(selection) + selection['cap']
        session = StubSession(max_rollouts=1000, rollouts=1000 - reserve + 1)
        recorder = sel.SelectionRecorder(session, resumable_stops=('weekly-stop',))
        self.assertIsNone(sel.session_round(session, recorder, selection, self.CANDIDATES, seeds={}, frozen={},
                                            blocking_stops=('weekly-stop',)))
        self.assertEqual((session.stop, session.refusal, session.store.entries), ('selection-reserve', None, []))

    def test_a_final_selection_that_runs_out_is_a_run_refusal(self):
        """The rollout cap reached inside the final selection: no candidate, and a refusal at run level."""
        session = StubSession(max_rollouts=1000)
        session.stop = 'unit-cap'          # a search stop: the selection still tries, then runs out
        recorder = sel.SelectionRecorder(session, resumable_stops=('weekly-stop',))
        result = sel.session_selection(session, recorder, optimizer_selection(), ('c' * 64, 'seed\n'),
                                       self.CANDIDATES, seeds={}, frozen={}, blocking_stops=('weekly-stop',))
        self.assertEqual((result['selected'], result['refused']), (None, 'optimizer-run-stopped'))
        self.assertEqual((session.stop, session.refusal), ('refused', 'selection-optimizer-run-stopped'))
        self.assertEqual(session.store.entries[-1]['refused'], 'optimizer-run-stopped')
        quota = StubSession(max_rollouts=1000)
        quota.evaluate = lambda *a: setattr(quota, 'stop', 'weekly-stop')   # a quota stop: resumable, no refusal
        result = sel.session_selection(quota, sel.SelectionRecorder(quota, resumable_stops=('weekly-stop',)),
                                       optimizer_selection(), ('c' * 64, 'seed\n'), self.CANDIDATES, seeds={},
                                       frozen={}, blocking_stops=('weekly-stop',))
        self.assertEqual((quota.stop, quota.refusal, quota.store.entries), ('weekly-stop', None, []))


if __name__ == '__main__':
    unittest.main()
