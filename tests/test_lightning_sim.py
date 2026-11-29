# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-090 T003: simulation harness for the Lightning gates (REQ-017, REQ-033).

Exact pool quantities are checked against moments computed here with rational arithmetic, independently of the
module; seeded draws are checked for determinism, order independence and agreement with the exact quantities within
simulation error. No rollout is spent.
"""
from __future__ import annotations

import io
import json
import math
import random
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from fractions import Fraction
from pathlib import Path

from agent_braid import lightning_stats as stats
from scripts import spec090_simulate as sim


def beta_moment(a: Fraction, b: Fraction, k: int) -> Fraction:
    out = Fraction(1)
    for j in range(k):
        out *= (a + j) / (a + b + j)
    return out


def exact_marginal_moments(mean: Fraction, rho: Fraction, share: Fraction) -> list[Fraction]:
    """E[p^k], k = 0..3, by brute polynomial expansion over the class mean, written independently of the module."""
    s = (1 - share * rho) / (rho * (1 - share)) - 1
    out = []
    for k in range(4):
        # E[p^k | m] = prod_j (s m + j) / (s + j): expand in powers of m.
        coeffs = [Fraction(1)]
        for j in range(k):
            nxt = [Fraction(0)] * (len(coeffs) + 1)
            for i, c in enumerate(coeffs):
                nxt[i] += c * j / (s + j)
                nxt[i + 1] += c * s / (s + j)
            coeffs = nxt
        if share == 0:
            moments = [mean ** i for i in range(len(coeffs))]
        else:
            kappa = 1 / (share * rho) - 1
            moments = [beta_moment(kappa * mean, kappa * (1 - mean), i) for i in range(len(coeffs))]
        out.append(sum((c * m for c, m in zip(coeffs, moments)), Fraction(0)))
    return out


class PoolModelTests(unittest.TestCase):
    def test_independent_pool_is_beta_with_icc_rho(self):
        for rho in (0.41, 0.52, 0.81):
            pool = sim.Pool(mean=0.9, rho=rho)
            s = 1 / rho - 1
            self.assertAlmostEqual(pool.prompt_concentration, s, places=12)
            for k in range(4):
                self.assertAlmostEqual(pool.moment(k), float(beta_moment(Fraction(0.9) * Fraction(s),
                                                                         (1 - Fraction(0.9)) * Fraction(s), k)),
                                       places=12)
            self.assertAlmostEqual(pool.within_prompt_icc(), rho, places=12)
            self.assertEqual(pool.between_class_variance, 0.0)

    def test_clustered_pool_moments_match_rational_expansion(self):
        for mean, rho, share in ((Fraction(9, 10), Fraction(41, 100), Fraction(1, 4)),
                                 (Fraction(3, 4), Fraction(81, 100), Fraction(1, 2)),
                                 (Fraction(19, 20), Fraction(13, 25), Fraction(9, 10))):
            pool = sim.Pool(mean=float(mean), rho=float(rho), class_share=float(share))
            exact = exact_marginal_moments(mean, rho, share)
            for k in range(4):
                self.assertAlmostEqual(pool.moment(k), float(exact[k]), places=12, msg=(mean, rho, share, k))
            p2, p3 = exact[2], exact[3]
            self.assertAlmostEqual(pool.pass_share(), float(3 * p2 - 2 * p3), places=12)
            self.assertAlmostEqual(pool.all_fail_rate(), float(1 - 3 * mean + 3 * p2 - p3), places=12)

    def test_clustering_keeps_the_within_prompt_correlation_and_mean(self):
        for share in (0.0, 0.2, 0.5, 0.9):
            pool = sim.Pool(mean=0.85, rho=0.52, class_share=share)
            self.assertAlmostEqual(pool.moment(1), 0.85, places=12)
            self.assertAlmostEqual(pool.within_prompt_icc(), 0.52, places=12)
            self.assertAlmostEqual(pool.between_class_variance, share * 0.52 * 0.85 * 0.15, places=12)

    def test_class_pass_icc_is_zero_when_independent_and_grows_with_share(self):
        values = [sim.Pool(mean=0.9, rho=0.41, class_share=s).class_pass_icc() for s in (0.0, 0.25, 0.5, 0.75)]
        self.assertEqual(values[0], 0.0)
        self.assertTrue(all(0 < a < b < 1 for a, b in zip(values[1:], values[2:])), values)

    def test_class_pass_icc_matches_rational_computation(self):
        mean, rho, share = Fraction(9, 10), Fraction(41, 100), Fraction(1, 2)
        s = (1 - share * rho) / (rho * (1 - share)) - 1
        kappa = 1 / (share * rho) - 1
        # g(m) = 3 E[p^2|m] - 2 E[p^3|m]; E[g] and E[g^2] by sampling-free quadrature over the Beta(kappa m, ...)
        # moments: expand g as a polynomial in m, square it, take moments.
        def cond(k):
            coeffs = [Fraction(1)]
            for j in range(k):
                nxt = [Fraction(0)] * (len(coeffs) + 1)
                for i, c in enumerate(coeffs):
                    nxt[i] += c * j / (s + j)
                    nxt[i + 1] += c * s / (s + j)
                coeffs = nxt
            return coeffs + [Fraction(0)] * (4 - len(coeffs))
        g = [3 * a - 2 * b for a, b in zip(cond(2), cond(3))]
        g2 = [Fraction(0)] * 7
        for i, a in enumerate(g):
            for j, b in enumerate(g):
                g2[i + j] += a * b
        mom = [beta_moment(kappa * mean, kappa * (1 - mean), i) for i in range(7)]
        eg = sum(c * m for c, m in zip(g, mom))
        eg2 = sum(c * m for c, m in zip(g2, mom))
        expected = (eg2 - eg ** 2) / (eg * (1 - eg))
        pool = sim.Pool(mean=float(mean), rho=float(rho), class_share=float(share))
        self.assertAlmostEqual(pool.class_pass_icc(), float(expected), places=12)

    def test_invalid_pools_are_refused(self):
        for kwargs in ({'mean': 0.0, 'rho': 0.5}, {'mean': 1.0, 'rho': 0.5}, {'mean': 0.5, 'rho': 0.0},
                       {'mean': 0.5, 'rho': 1.0}, {'mean': 0.5, 'rho': 0.5, 'class_share': 1.0},
                       {'mean': 0.5, 'rho': 0.5, 'class_share': -0.1}, {'mean': float('nan'), 'rho': 0.5},
                       {'mean': 0.5, 'rho': True}, {'mean': '0.5', 'rho': 0.5}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                sim.Pool(**kwargs)


class CalibrationTests(unittest.TestCase):
    def test_mean_for_pass_share_hits_the_boundary(self):
        for rho in sim.OBSERVED_RHO:
            for share in (0.0, 0.25, 0.5, 0.75):
                with self.subTest(rho=rho, share=share):
                    pool = sim.pool_for_pass_share(0.80, rho=rho, class_share=share)
                    self.assertAlmostEqual(pool.pass_share(), 0.80, places=12)
                    self.assertEqual((pool.rho, pool.class_share), (rho, share))

    def test_mean_for_all_fail_rate_hits_theta(self):
        for theta in (0.005, 0.02, 0.04, 0.1):
            for rho in sim.OBSERVED_RHO:
                with self.subTest(theta=theta, rho=rho):
                    pool = sim.pool_for_all_fail_rate(theta, rho=rho, class_share=0.5)
                    self.assertAlmostEqual(pool.all_fail_rate(), theta, places=12)

    def test_unreachable_targets_are_refused(self):
        for target in (0.0, 1.0, 1.5, float('nan')):
            with self.subTest(target=target), self.assertRaises(ValueError):
                sim.pool_for_pass_share(target, rho=0.5)


class AnovaIccTests(unittest.TestCase):
    def test_matches_one_way_anova_by_hand(self):
        counts, k = [3, 3, 0, 2, 1, 3], 3
        rows = [[1] * c + [0] * (k - c) for c in counts]
        n = len(rows)
        grand = sum(map(sum, rows)) / (n * k)
        msb = k * sum((sum(r) / k - grand) ** 2 for r in rows) / (n - 1)
        msw = sum((y - sum(r) / k) ** 2 for r in rows for y in r) / (n * (k - 1))
        self.assertAlmostEqual(sim.anova_icc(counts, k), (msb - msw) / (msb + (k - 1) * msw), places=12)

    def test_degenerate_inputs(self):
        self.assertIsNone(sim.anova_icc([3, 3, 3], 3))
        self.assertIsNone(sim.anova_icc([0, 0], 3))
        for counts, k in (([1], 3), ([4, 1], 3), ([1, 2], 1), ([1, -1], 3)):
            with self.subTest(counts=counts, k=k), self.assertRaises(ValueError):
                sim.anova_icc(counts, k)


class DrawTests(unittest.TestCase):
    POOL = sim.Pool(mean=0.88, rho=0.52, class_share=0.5)

    def test_draws_are_deterministic_and_seed_sensitive(self):
        a = sim.draw_replicate(self.POOL, seed=7, label='t', index=3, prompts=100, classes=7)
        b = sim.draw_replicate(self.POOL, seed=7, label='t', index=3, prompts=100, classes=7)
        c = sim.draw_replicate(self.POOL, seed=8, label='t', index=3, prompts=100, classes=7)
        self.assertEqual(a, b)
        self.assertNotEqual(a.counts, c.counts)
        self.assertEqual(len(a.counts), 100)
        self.assertTrue(all(0 <= x <= 3 for x in a.counts))

    def test_replicate_streams_do_not_depend_on_order(self):
        later = sim.draw_replicate(self.POOL, seed=1, label='x', index=9, prompts=30, classes=5)
        for i in range(9):
            sim.draw_replicate(self.POOL, seed=1, label='x', index=i, prompts=30, classes=5)
        self.assertEqual(sim.draw_replicate(self.POOL, seed=1, label='x', index=9, prompts=30, classes=5), later)
        other = sim.draw_replicate(self.POOL, seed=1, label='y', index=9, prompts=30, classes=5)
        self.assertNotEqual(other.counts, later.counts)

    def test_classes_are_balanced_and_share_one_latent_mean(self):
        rep = sim.draw_replicate(self.POOL, seed=2, label='c', index=0, prompts=100, classes=7)
        sizes = [rep.class_of.count(c) for c in range(7)]
        self.assertEqual(sorted(sizes), [14] * 5 + [15] * 2)
        self.assertEqual(len(rep.class_means), 7)
        independent = sim.draw_replicate(sim.Pool(mean=0.88, rho=0.52), seed=2, label='c', index=0, prompts=100,
                                         classes=7)
        self.assertEqual(set(independent.class_means), {0.88})

    def test_record_digest_is_stable(self):
        reps = [sim.draw_replicate(self.POOL, seed=5, label='d', index=i, prompts=20, classes=4) for i in range(3)]
        self.assertEqual(sim.draws_digest(reps), sim.draws_digest(list(reps)))
        self.assertRegex(sim.draws_digest(reps), r'^sha256:[0-9a-f]{64}$')
        self.assertNotEqual(sim.draws_digest(reps), sim.draws_digest(reps[:2]))

    def test_repetitions_and_sizes_are_validated(self):
        for kwargs in ({'prompts': 0, 'classes': 1}, {'prompts': 5, 'classes': 0}, {'prompts': 5, 'classes': 6},
                       {'prompts': 5, 'classes': 2, 'repetitions': 0}, {'prompts': True, 'classes': 1}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                sim.draw_replicate(self.POOL, seed=0, label='v', index=0, **kwargs)

    def test_counts_follow_the_given_probabilities(self):
        rng = random.Random('fixed')
        self.assertEqual(sim.draw_counts([0.0, 1.0, 0.0, 1.0], 3, rng), [0, 3, 0, 3])


class SimulationAgreementTests(unittest.TestCase):
    """Large seeded draws agree with the exact pool quantities within simulation error."""

    def _check(self, pool: sim.Pool, label: str):
        reps = [sim.draw_replicate(pool, seed=11, label=label, index=i, prompts=100, classes=10) for i in range(300)]
        n = 100 * len(reps)
        passing = sum(sum(1 for c in r.counts if c >= 2) for r in reps)
        zero = sum(sum(1 for c in r.counts if c == 0) for r in reps)
        p, t = pool.pass_share(), pool.all_fail_rate()
        # Clustering inflates the variance of the pooled share; a 1 + (m - 1) rho_class design effect bounds it.
        deff = 1 + (10 - 1) * pool.class_pass_icc()
        self.assertLess(abs(passing / n - p), 5 * math.sqrt(deff * p * (1 - p) / n))
        self.assertLess(abs(zero / n - t), 5 * math.sqrt(deff * t * (1 - t) / n) + 1e-3)
        iccs = [sim.anova_icc(r.counts, 3) for r in reps]
        iccs = [x for x in iccs if x is not None]
        self.assertLess(abs(sum(iccs) / len(iccs) - pool.within_prompt_icc()), 0.03)

    def test_independent_scenario(self):
        for rho in sim.OBSERVED_RHO:
            with self.subTest(rho=rho):
                self._check(sim.pool_for_pass_share(0.80, rho=rho), f'i{rho}')

    def test_clustered_scenario(self):
        pool = sim.pool_for_pass_share(0.80, rho=0.52, class_share=0.5)
        self._check(pool, 'clustered')
        reps = [sim.draw_replicate(pool, seed=3, label='v', index=i, prompts=100, classes=10) for i in range(200)]
        means = [m for r in reps for m in r.class_means]
        mu = sum(means) / len(means)
        var = sum((m - mu) ** 2 for m in means) / (len(means) - 1)
        self.assertLess(abs(var - pool.between_class_variance) / pool.between_class_variance, 0.15)


class MajorityTests(unittest.TestCase):
    def test_strict_majority(self):
        self.assertEqual([sim.majority_pass(c, 3) for c in range(4)], [False, False, True, True])
        self.assertEqual([sim.majority_pass(c, 4) for c in range(5)], [False, False, False, True, True])


class MonteCarloIntervalTests(unittest.TestCase):
    def test_uses_exact_bounds(self):
        lo, hi = sim.mc_interval(37, 1000, 0.01)
        self.assertEqual(lo, stats.clopper_pearson_lower(37, 1000, 0.005))
        self.assertEqual(hi, stats.clopper_pearson_upper(37, 1000, 0.005))
        self.assertEqual(sim.mc_interval(0, 50, 0.01)[0], 0.0)
        self.assertEqual(sim.mc_interval(50, 50, 0.01)[1], 1.0)


class CliTests(unittest.TestCase):
    ARGS = ['--check', '--seed', '42', '--replicates', '20', '--prompts', '40', '--classes', '5',
            '--pass-share', '0.8', '--rho', '0.41', '0.81', '--class-share', '0', '0.5']

    def _run(self, argv):
        out = io.StringIO()
        with redirect_stdout(out):
            code = sim.main(argv)
        return code, out.getvalue()

    def test_check_mode_writes_a_deterministic_record(self):
        code, first = self._run(self.ARGS)
        self.assertEqual(code, 0)
        _, second = self._run(self.ARGS)
        self.assertEqual(first, second)
        record = json.loads(first)
        self.assertEqual(record['schema'], sim.SCHEMA)
        self.assertEqual(record['mode'], 'check')
        self.assertEqual(record['seed'], 42)
        self.assertIn('python', record)
        self.assertEqual(len(record['scenarios']), 4)
        for scenario in record['scenarios']:
            self.assertRegex(scenario['drawsDigest'], r'^sha256:[0-9a-f]{64}$')
            self.assertAlmostEqual(scenario['exact']['passShare'], 0.8, places=10)
            lo, hi = scenario['simulated']['passShareInterval']
            self.assertLessEqual(lo, scenario['simulated']['passShare'])
            self.assertLessEqual(scenario['simulated']['passShare'], hi)
        _, other = self._run([a if a != '42' else '43' for a in self.ARGS])
        self.assertNotEqual(json.loads(other)['scenarios'][0]['drawsDigest'],
                            record['scenarios'][0]['drawsDigest'])

    def test_out_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'rec.json'
            code, printed = self._run(self.ARGS + ['--out', str(path)])
            self.assertEqual(code, 0)
            self.assertEqual(printed, '')
            self.assertEqual(json.loads(path.read_text())['mode'], 'check')

    def test_a_mode_is_required_and_exclusive(self):
        self.assertIn('check', sim.MODES)
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            sim.main(['--seed', '1'])

    def test_required_parameters_have_no_defaults(self):
        for drop in ('--seed', '--prompts', '--classes', '--pass-share'):
            argv = list(self.ARGS)
            i = argv.index(drop)
            del argv[i:i + 2]
            with self.subTest(drop=drop), redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()), \
                    self.assertRaises(SystemExit):
                sim.main(argv)


if __name__ == '__main__':
    unittest.main()
