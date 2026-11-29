# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-090 T002: exact statistics for the Lightning gates (REQ-002, REQ-003, REQ-009, REQ-031).

Reference values come from the specification (SC-002, SC-004, SC-013, research.md R2 and R4), from closed forms
(x = 0, x = n, n = 1), from published two-sided Clopper-Pearson intervals, and from exact rational binomial sums
computed here independently of the module under test.
"""
from __future__ import annotations

import math
import unittest
from fractions import Fraction
from statistics import NormalDist

from agent_braid import lightning_stats as stats


def exact_tail_ge(x: int, n: int, p: Fraction) -> Fraction:
    return sum((math.comb(n, k) * p ** k * (1 - p) ** (n - k) for k in range(x, n + 1)), Fraction(0))


def exact_tail_le(x: int, n: int, p: Fraction) -> Fraction:
    return sum((math.comb(n, k) * p ** k * (1 - p) ** (n - k) for k in range(x + 1)), Fraction(0))


class BinomialTests(unittest.TestCase):
    def test_cdf_and_sf_match_exact_sums(self):
        for n, x, p in ((10, 3, Fraction(3, 10)), (100, 88, Fraction(17, 20)), (1, 0, Fraction(1, 2)),
                        (300, 12, Fraction(1, 25))):
            with self.subTest(n=n, x=x):
                self.assertAlmostEqual(stats.binom_cdf(x, n, float(p)), float(exact_tail_le(x, n, p)), places=12)
                self.assertAlmostEqual(stats.binom_sf(x, n, float(p)), float(exact_tail_ge(x, n, p)), places=12)

    def test_degenerate_probabilities(self):
        self.assertEqual(stats.binom_cdf(0, 5, 0.0), 1.0)
        self.assertEqual(stats.binom_cdf(4, 5, 1.0), 0.0)
        self.assertEqual(stats.binom_sf(5, 5, 1.0), 1.0)
        self.assertEqual(stats.binom_sf(1, 5, 0.0), 0.0)
        self.assertEqual(stats.binom_sf(0, 5, 0.3), 1.0)
        self.assertEqual(stats.binom_cdf(5, 5, 0.3), 1.0)

    def test_invalid_tail_inputs_are_refused(self):
        for x, n, p in ((2, 5, float('nan')), (2, 5, 1.5), (2, 5, -0.1), (2, -5, 0.3), (2, 5.0, 0.3), (2.0, 5, 0.3)):
            with self.subTest(x=x, n=n, p=p):
                with self.assertRaises(ValueError):
                    stats.binom_cdf(x, n, p)
                with self.assertRaises(ValueError):
                    stats.binom_sf(x, n, p)


class ClopperPearsonTests(unittest.TestCase):
    def test_sc002_lower_bound_of_88_of_100(self):
        self.assertEqual(round(stats.clopper_pearson_lower(88, 100, 0.05), 4), 0.8128)

    def test_sc004_all_fail_bound_of_2_of_100(self):
        self.assertEqual(round(stats.all_fail_upper_bound(2, 100, 0.05), 4), 0.0616)

    def test_research_r2_upper_bounds_for_0_to_4_zero_prompts(self):
        for zeros, expected in enumerate((0.0295, 0.0466, 0.0616, 0.0757, 0.0892)):
            with self.subTest(zeros=zeros):
                self.assertEqual(round(stats.all_fail_upper_bound(zeros, 100, 0.05), 4), expected)

    def test_published_two_sided_interval_7_of_20(self):
        # R binom.test(7, 20) and scipy binomtest(7, 20).proportion_ci(): (0.1539092, 0.5921885).
        self.assertAlmostEqual(stats.clopper_pearson_lower(7, 20, 0.025), 0.1539092, places=6)
        self.assertAlmostEqual(stats.clopper_pearson_upper(7, 20, 0.025), 0.5921885, places=6)

    def test_closed_forms_at_the_edges(self):
        for n in (1, 3, 100):
            for alpha in (0.05, 0.01):
                with self.subTest(n=n, alpha=alpha):
                    self.assertEqual(stats.clopper_pearson_lower(0, n, alpha), 0.0)
                    self.assertEqual(stats.clopper_pearson_upper(n, n, alpha), 1.0)
                    self.assertAlmostEqual(stats.clopper_pearson_upper(0, n, alpha), 1 - alpha ** (1 / n), places=12)
                    self.assertAlmostEqual(stats.clopper_pearson_lower(n, n, alpha), alpha ** (1 / n), places=12)
        self.assertAlmostEqual(stats.clopper_pearson_lower(1, 1, 0.05), 0.05, places=12)
        self.assertAlmostEqual(stats.clopper_pearson_upper(0, 1, 0.05), 0.95, places=12)

    def test_bounds_solve_the_exact_tail_equation(self):
        for x, n, alpha in ((88, 100, 0.05), (2, 100, 0.05), (50, 100, 0.01), (1, 7, 0.1), (299, 300, 0.05)):
            with self.subTest(x=x, n=n, alpha=alpha):
                low = Fraction(stats.clopper_pearson_lower(x, n, alpha))
                up = Fraction(stats.clopper_pearson_upper(x, n, alpha))
                self.assertAlmostEqual(float(exact_tail_ge(x, n, low)), alpha, places=9)
                self.assertAlmostEqual(float(exact_tail_le(x, n, up)), alpha, places=9)
                self.assertLess(low, Fraction(x, n))
                self.assertGreater(up, Fraction(x, n))

    def test_small_alpha_keeps_relative_precision(self):
        for x, n in ((3, 100), (97, 100)):
            with self.subTest(x=x, n=n):
                up = Fraction(stats.clopper_pearson_upper(x, n, 1e-12))
                low = Fraction(stats.clopper_pearson_lower(x, n, 1e-12))
                self.assertAlmostEqual(float(exact_tail_le(x, n, up)) / 1e-12, 1.0, places=6)
                self.assertAlmostEqual(float(exact_tail_ge(x, n, low)) / 1e-12, 1.0, places=6)

    def test_large_n_is_fast_enough_for_simulation(self):
        # Normal approximation 0.9 - 1.645 * sqrt(0.09 / 3000) = 0.8910; exact agrees to three decimals.
        self.assertAlmostEqual(stats.clopper_pearson_lower(2700, 3000, 0.05), 0.8908, places=3)

    def test_alpha_is_a_parameter_not_a_constant(self):
        self.assertGreater(stats.clopper_pearson_lower(88, 100, 0.10), stats.clopper_pearson_lower(88, 100, 0.05))
        self.assertLess(stats.all_fail_upper_bound(2, 100, 0.10), stats.all_fail_upper_bound(2, 100, 0.05))

    def test_invalid_inputs_are_refused(self):
        for args in ((-1, 10, 0.05), (11, 10, 0.05), (0, 0, 0.05), (1, 10, 0.0), (1, 10, 1.0), (1, 10, 0.7),
                     (1.5, 10, 0.05), (True, 10, 0.05)):
            with self.subTest(args=args):
                with self.assertRaises(ValueError):
                    stats.clopper_pearson_lower(*args)
                with self.assertRaises(ValueError):
                    stats.clopper_pearson_upper(*args)


class PairedTests(unittest.TestCase):
    def test_research_r4_five_pairs(self):
        self.assertEqual(stats.sign_test(5, 0), 1 / 32)
        self.assertEqual(stats.mcnemar_exact(5, 0), 0.0625)
        self.assertEqual(stats.mcnemar_exact(0, 5), 0.0625)
        self.assertEqual(stats.sign_test(4, 1), 6 / 32)
        self.assertEqual(stats.sign_test(0, 5), 1.0)

    def test_hand_computed_values(self):
        # sign_test(b, c) = P(X >= b), X ~ Binomial(b + c, 1/2).
        self.assertAlmostEqual(stats.sign_test(9, 3), float(exact_tail_ge(9, 12, Fraction(1, 2))), places=15)
        self.assertAlmostEqual(stats.sign_test(9, 3), 299 / 4096, places=15)
        # Two-sided McNemar doubles the smaller tail and caps at 1.
        self.assertAlmostEqual(stats.mcnemar_exact(9, 3), 2 * 299 / 4096, places=15)
        self.assertAlmostEqual(stats.mcnemar_exact(3, 9), 2 * 299 / 4096, places=15)
        self.assertEqual(stats.mcnemar_exact(4, 4), 1.0)
        self.assertEqual(stats.mcnemar_exact(1, 0), 1.0)

    def test_no_discordant_pairs_gives_p_one(self):
        self.assertEqual(stats.sign_test(0, 0), 1.0)
        self.assertEqual(stats.mcnemar_exact(0, 0), 1.0)

    def test_invalid_counts_are_refused(self):
        for b, c in ((-1, 2), (2, -1), (1.0, 2), (False, 2)):
            with self.subTest(b=b, c=c):
                with self.assertRaises(ValueError):
                    stats.sign_test(b, c)
                with self.assertRaises(ValueError):
                    stats.mcnemar_exact(b, c)


class HolmTests(unittest.TestCase):
    def test_textbook_example(self):
        pvalues = [0.01, 0.04, 0.03, 0.005]
        adjusted = stats.holm_adjust(pvalues)
        for got, expected in zip(adjusted, [0.03, 0.06, 0.06, 0.02]):
            self.assertAlmostEqual(got, expected, places=12)
        self.assertEqual(stats.holm_reject(pvalues, 0.05), [True, False, False, True])
        self.assertEqual(stats.holm_reject(pvalues, 0.10), [True, True, True, True])

    def test_step_down_stops_at_the_first_failure(self):
        # 0.02 * 3 = 0.06 > 0.05 fails, so 0.021 is not rejected although 0.021 * 2 < 0.05.
        self.assertEqual(stats.holm_reject([0.02, 0.021, 0.9], 0.05), [False, False, False])

    def test_capped_at_one_single_and_empty(self):
        self.assertEqual(stats.holm_adjust([0.6, 0.7]), [1.0, 1.0])
        self.assertEqual(stats.holm_adjust([0.04]), [0.04])
        self.assertEqual(stats.holm_reject([0.04], 0.05), [True])
        self.assertEqual(stats.holm_adjust([]), [])
        self.assertEqual(stats.holm_reject([], 0.05), [])

    def test_invalid_inputs_are_refused(self):
        with self.assertRaises(ValueError):
            stats.holm_adjust([0.1, 1.2])
        with self.assertRaises(ValueError):
            stats.holm_reject([0.1], 0.0)


class SizingTests(unittest.TestCase):
    SC013 = dict(discordance=0.30, discordance_upper=0.33, family_alpha=0.05, max_challengers=3, power=0.80,
                 margin=0.02, target=0.07)

    def test_sc013_confirmation_size(self):
        z = NormalDist().inv_cdf
        sigma = math.sqrt(0.30 - 0.07 ** 2)
        expected = math.ceil(((z(1 - 0.05 / 3) + z(0.80)) * sigma / (0.07 - 0.02)) ** 2)
        self.assertEqual(expected, 1041)  # z terms 2.1280 + 0.8416, sigma_m^2 0.2951; 1040.99
        self.assertEqual(stats.confirmation_size(**self.SC013), 1041)

    def test_sc013_elimination_repetitions(self):
        self.assertEqual(stats.elimination_repetitions(cost_ratio=8, rho=0.5), 3)

    def test_sc013_refuses_target_above_the_discordance_bound(self):
        with self.assertRaises(stats.SizingError) as caught:
            stats.confirmation_size(**{**self.SC013, 'target': 0.35})
        self.assertEqual(caught.exception.code, 'target-exceeds-discordance-bound')

    def test_target_must_exceed_margin(self):
        for target in (0.02, 0.01):
            with self.subTest(target=target), self.assertRaises(stats.SizingError) as caught:
                stats.confirmation_size(**{**self.SC013, 'target': target})
            self.assertEqual(caught.exception.code, 'target-not-above-margin')

    def test_target_equal_to_the_discordance_bound_is_sized(self):
        n = stats.confirmation_size(**{**self.SC013, 'target': 0.33, 'discordance_upper': 0.33})
        self.assertGreater(n, 0)

    def test_power_must_exceed_alpha_prime(self):
        with self.assertRaises(ValueError):
            stats.confirmation_size(**{**self.SC013, 'power': 0.01})

    def test_nonfinite_inputs_are_refused_by_name(self):
        nan = float('nan')
        for override in ({'margin': nan}, {'target': nan}, {'discordance': nan}, {'family_alpha': nan},
                         {'target': 'x'}):
            with self.subTest(override=override):
                with self.assertRaises(ValueError):
                    stats.confirmation_size(**{**self.SC013, **override})
                args = {k: v for k, v in {**self.SC013, **override}.items()
                        if k not in ('power', 'discordance_upper')}
                with self.assertRaises(ValueError):
                    stats.confirmation_power(100, **args)
        args = {k: v for k, v in self.SC013.items() if k not in ('power', 'discordance_upper')}
        with self.assertRaises(ValueError):
            stats.confirmation_power(-1, **args)

    def test_nonpositive_variance_is_refused(self):
        with self.assertRaises(stats.SizingError) as caught:
            stats.confirmation_size(**{**self.SC013, 'discordance': 0.004, 'discordance_upper': 0.2})
        self.assertEqual(caught.exception.code, 'nonpositive-variance')

    def test_point_estimate_above_its_bound_is_refused(self):
        with self.assertRaises(ValueError):
            stats.confirmation_size(**{**self.SC013, 'discordance_upper': 0.25})

    def test_size_reaches_the_requested_power_and_one_less_does_not(self):
        args = {k: v for k, v in self.SC013.items() if k not in ('power', 'discordance_upper')}
        n = stats.confirmation_size(**self.SC013)
        self.assertGreaterEqual(stats.confirmation_power(n, **args), 0.80)
        self.assertLess(stats.confirmation_power(n - 1, **args), 0.80)

    def test_power_function_at_n_zero_is_alpha_prime(self):
        # Plan.md: at a true advantage of exactly the margin the power is alpha'; the formula's power function at
        # n = 0 reduces to alpha' as well.
        args = {k: v for k, v in self.SC013.items() if k not in ('power', 'discordance_upper')}
        self.assertAlmostEqual(stats.confirmation_power(0, **args), 0.05 / 3, places=12)

    def test_check_slice_rejects_an_underpowered_slice_and_names_the_size(self):
        with self.assertRaises(stats.SizingError) as caught:
            stats.check_slice(5, **self.SC013)
        self.assertEqual(caught.exception.code, 'underpowered-slice')
        self.assertEqual(caught.exception.needed, 1041)
        self.assertIn('1041', str(caught.exception))
        self.assertEqual(stats.check_slice(1041, **self.SC013), 1041)
        self.assertEqual(stats.check_slice(2000, **self.SC013), 1041)

    def test_parameters_move_the_size_in_the_right_direction(self):
        base = stats.confirmation_size(**self.SC013)
        self.assertLess(stats.confirmation_size(**{**self.SC013, 'max_challengers': 1}), base)
        self.assertGreater(stats.confirmation_size(**{**self.SC013, 'power': 0.90}), base)
        self.assertLess(stats.confirmation_size(**{**self.SC013, 'target': 0.10}), base)
        self.assertGreater(stats.confirmation_size(**{**self.SC013, 'margin': 0.04}), base)

    def test_invalid_sizing_inputs(self):
        for override in ({'family_alpha': 0.0}, {'family_alpha': 1.0}, {'power': 1.0}, {'power': 0.0},
                         {'max_challengers': 0}, {'max_challengers': 2.5}, {'margin': -0.01},
                         {'discordance': 1.2, 'discordance_upper': 1.3}, {'discordance': -0.1}):
            with self.subTest(override=override), self.assertRaises(ValueError):
                stats.confirmation_size(**{**self.SC013, **override})

    def test_elimination_repetitions_rounding_and_floor(self):
        self.assertEqual(stats.elimination_repetitions(cost_ratio=6, rho=0.41), 3)   # sqrt(8.63) = 2.94
        self.assertEqual(stats.elimination_repetitions(cost_ratio=10, rho=0.52), 3)  # sqrt(9.23) = 3.04
        self.assertEqual(stats.elimination_repetitions(cost_ratio=1, rho=0.9), 1)    # sqrt(0.11) -> max(1, 0)
        self.assertEqual(stats.elimination_repetitions(cost_ratio=1, rho=0.5), 1)
        self.assertEqual(stats.elimination_repetitions(cost_ratio=6.25, rho=0.5), 3)  # sqrt(6.25) = 2.5, half up
        for cost_ratio, rho in ((0, 0.5), (-1, 0.5), (8, 0.0), (8, 1.0), (8, 1.5), (float('inf'), 0.5),
                                (float('nan'), 0.5), (8, float('nan'))):
            with self.subTest(cost_ratio=cost_ratio, rho=rho), self.assertRaises(ValueError):
                stats.elimination_repetitions(cost_ratio=cost_ratio, rho=rho)


if __name__ == '__main__':
    unittest.main()
