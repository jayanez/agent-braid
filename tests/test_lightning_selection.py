# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-090 T006: paired, synchronized selection (REQ-008 to REQ-011, REQ-031, REQ-034, REQ-035, REQ-041).

Scoring is a fake; no rollout is spent. Exact p-values are checked against brute-force enumeration.
"""
from __future__ import annotations

import dataclasses
import itertools
import math
import unittest
from fractions import Fraction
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


if __name__ == '__main__':
    unittest.main()
