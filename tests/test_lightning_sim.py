# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-090 T003: simulation harness for the Lightning gates (REQ-017, REQ-033).

Exact pool quantities are checked against moments computed here with rational arithmetic, independently of the
module; seeded draws are checked for determinism, order independence and agreement with the exact quantities within
simulation error. No rollout is spent.
"""
from __future__ import annotations

import io
import itertools
import json
import math
import random
import tempfile
import hashlib
import unittest
from unittest import mock
from contextlib import redirect_stderr, redirect_stdout
from fractions import Fraction
from pathlib import Path
from statistics import NormalDist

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


class RepetitionTests(unittest.TestCase):
    def test_outcome_rates_match_the_beta_binomial(self):
        mean, rho = Fraction(17, 20), Fraction(13, 25)
        s = 1 / rho - 1
        a, b = mean * s, (1 - mean) * s
        pool = sim.Pool(mean=float(mean), rho=float(rho))
        for k in (1, 2, 3, 4, 5, 7):
            def pmf(c):
                # C(k, c) B(a + c, b + k - c) / B(a, b) as rising factorials
                num = Fraction(1)
                for j in range(c):
                    num *= a + j
                for j in range(k - c):
                    num *= b + j
                den = Fraction(1)
                for j in range(k):
                    den *= a + b + j
                return math.comb(k, c) * num / den
            with self.subTest(k=k):
                self.assertAlmostEqual(pool.all_fail_rate(k), float(pmf(0)), places=12)
                self.assertAlmostEqual(pool.pass_share(k), float(sum(pmf(c) for c in range(k + 1) if 2 * c > k)),
                                       places=12)

    def test_unknown_outcome_is_refused(self):
        with self.assertRaises(ValueError):
            sim.Pool(mean=0.5, rho=0.5).outcome_rate('some', 3)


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


class ClassCorrelationTests(unittest.TestCase):
    def test_class_icc_matches_seeded_within_class_pairs(self):
        for share, outcome in ((0.5, 'pass'), (0.75, 'pass'), (0.75, 'all-fail')):
            pool = sim.pool_for_pass_share(0.80, rho=0.52, class_share=share)
            xs, ys = [], []
            for i in range(4000):
                rep = sim.draw_replicate(pool, seed=9, label=f'pairs{share}', index=i, prompts=2, classes=1)
                first, second = rep.counts
                test = (lambda c: c >= 2) if outcome == 'pass' else (lambda c: c == 0)
                xs.append(float(test(first)))
                ys.append(float(test(second)))
            mx, my = sum(xs) / len(xs), sum(ys) / len(ys)
            cov = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / len(xs)
            corr = cov / math.sqrt(mx * (1 - mx) * my * (1 - my))
            with self.subTest(share=share, outcome=outcome):
                self.assertLess(abs(corr - pool.class_icc(outcome)), 0.05)


class SplitIccTests(unittest.TestCase):
    def _mean_icc(self, pool, label):
        iccs = [sim.anova_icc(list(sim.draw_replicate(pool, seed=4, label=label, index=i, prompts=100,
                                                       classes=7).counts), 3) for i in range(400)]
        return sum(iccs) / len(iccs)

    def test_independent_split_icc_estimates_rho(self):
        pool = sim.pool_for_pass_share(0.80, rho=0.41)
        self.assertLess(abs(self._mean_icc(pool, 'ind') - 0.41), 0.015)

    def test_clustered_split_icc_reads_below_the_marginal_rho(self):
        pool = sim.pool_for_pass_share(0.80, rho=0.41, class_share=0.75)
        self.assertAlmostEqual(pool.within_prompt_icc(), 0.41, places=12)
        self.assertLess(self._mean_icc(pool, 'clu'), 0.39)


class GoldenDrawTests(unittest.TestCase):
    def test_draws_are_pinned(self):
        # Integer outcomes are pinned exactly (same on CPython 3.12 to 3.15, macOS and Linux); a change means recorded
        # simulation evidence no longer replays. The latent p go through libm, so they are pinned to 1e-12.
        pool = sim.Pool(mean=0.88, rho=0.52, class_share=0.5)
        reps = [sim.draw_replicate(pool, seed=2026, label='golden', index=i, prompts=12, classes=3) for i in range(2)]
        self.assertEqual(sim.draws_digest(reps),
                         'sha256:de3ad3610b6169760d4867281b0fdc7e3bde8985b44499315249d33a6d234fb5')
        for actual, expected in zip(reps[0].probabilities[:4] + reps[0].class_means,
                                    (0.9964646551013936, 1.0, 1.0, 0.9976137588692608,
                                     0.9565536630544852, 0.9992346487823522, 0.9996548852764494)):
            self.assertTrue(math.isclose(actual, expected, rel_tol=1e-12), (actual, expected))

    def test_digest_reads_integer_outcomes_only(self):
        a = sim.Replicate((0.5, 0.7), (1, 2), (0, 1), (0.6, 0.6))
        b = sim.Replicate((0.5000000000000001, 0.7), (1, 2), (0, 1), (0.6, 0.6000000000000001))
        c = sim.Replicate((0.5, 0.7), (2, 2), (0, 1), (0.6, 0.6))
        self.assertEqual(sim.draws_digest([a]), sim.draws_digest([b]))
        self.assertNotEqual(sim.draws_digest([a]), sim.draws_digest([c]))
        hit = sim.Replicate((0.5, 0.7), (0, 2), (0, 1), (0.6, 0.6), (True, False))
        miss = sim.Replicate((0.5, 0.7), (0, 2), (0, 1), (0.6, 0.6), (False, False))
        self.assertNotEqual(sim.draws_digest([hit]), sim.draws_digest([miss]))
        self.assertEqual(sim.draws_digest([miss]), sim.draws_digest([sim.Replicate((0.5, 0.7), (0, 2), (0, 1),
                                                                                    (0.6, 0.6))]))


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
        self.assertRegex(record['platform'], r'^[a-z0-9_]+-[a-z0-9_]+$')
        self.assertEqual(list(record['results']), ['check'])
        scenarios = record['results']['check']['scenarios']
        self.assertEqual(len(scenarios), 4)
        for scenario in scenarios:
            self.assertRegex(scenario['drawsDigest'], r'^sha256:[0-9a-f]{64}$')
            self.assertAlmostEqual(scenario['exact']['passShare'], 0.8, places=10)
            lo, hi = scenario['simulated']['passShareInterval']
            self.assertLessEqual(lo, scenario['simulated']['passShare'])
            self.assertLessEqual(scenario['simulated']['passShare'], hi)
        _, other = self._run([a if a != '42' else '43' for a in self.ARGS])
        self.assertNotEqual(json.loads(other)['results']['check']['scenarios'][0]['drawsDigest'],
                            scenarios[0]['drawsDigest'])

    def test_out_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'rec.json'
            code, printed = self._run(self.ARGS + ['--out', str(path)])
            self.assertEqual(code, 0)
            self.assertEqual(printed, '')
            self.assertEqual(json.loads(path.read_text())['mode'], 'check')

    def _err(self, argv):
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()) as err, self.assertRaises(SystemExit):
            sim.main(argv)
        return err.getvalue()

    def _params_file(self, tmp, values):
        path = Path(tmp) / 'params.json'
        path.write_text(json.dumps(values))
        return path

    def test_params_file_supplies_options_and_the_command_line_wins(self):
        values = {'seed': 42, 'replicates': 20, 'prompts': 40, 'classes': 5, 'pass_share': 0.8,
                  'rho': [0.41, 0.81], 'class_share': [0, 0.5]}
        with tempfile.TemporaryDirectory() as tmp:
            path = self._params_file(tmp, values)
            _, from_file = self._run(['--check', '--params', str(path)])
            _, from_cli = self._run(self.ARGS)
            a, b = json.loads(from_file), json.loads(from_cli)
            self.assertEqual(a['results'], b['results'])
            self.assertRegex(a['params']['sha256'], r'^sha256:[0-9a-f]{64}$')
            self.assertIsNone(b['params'])
            _, overridden = self._run(['--check', '--params', str(path), '--seed', '43'])
            self.assertEqual(json.loads(overridden)['seed'], 43)

    def test_params_file_is_validated(self):
        with tempfile.TemporaryDirectory() as tmp:
            for values in ({'nonsense': 1}, {'mode': 'check'}, {'out': 'x'}, {'seed': None}, {'seed': True},
                           [1, 2], {'prompts': 0}):
                with self.subTest(values=values):
                    self._err(['--check', '--params', str(self._params_file(tmp, values))])
            bad = Path(tmp) / 'bad.json'
            bad.write_text('{')
            self._err(['--check', '--params', str(bad)])

    def test_a_mode_can_run_from_its_default_params_file(self):
        values = {'seed': 42, 'replicates': 20, 'prompts': 40, 'classes': 5, 'pass_share': 0.8,
                  'rho': [0.41, 0.81], 'class_share': [0, 0.5]}
        with tempfile.TemporaryDirectory() as tmp:
            path = self._params_file(tmp, values)
            original = sim.MODES['check']
            sim.MODES['check'] = sim.Mode(original.help, original.required, original.run, default_params=str(path))
            try:
                _, printed = self._run(['--check'])
            finally:
                sim.MODES['check'] = original
            _, from_cli = self._run(self.ARGS)
            self.assertEqual(json.loads(printed)['results'], json.loads(from_cli)['results'])

    def test_one_replicate_is_refused(self):
        argv = list(self.ARGS)
        argv[argv.index('--replicates') + 1] = '1'
        self.assertIn('at least two replicates', self._err(argv))

    def test_exact_quantities_follow_the_repetitions(self):
        argv = [a for a in self.ARGS] + ['--repetitions', '5']
        argv[argv.index('--replicates') + 1] = '300'
        _, printed = self._run(argv)
        for scenario in json.loads(printed)['results']['check']['scenarios']:
            exact, simulated = scenario['exact'], scenario['simulated']
            self.assertAlmostEqual(exact['passShare'], 0.8, places=10)
            for key, interval in (('passShare', 'passShareInterval'), ('allFailRate', 'allFailInterval')):
                lo, hi = simulated[interval]
                width = hi - lo
                self.assertLess(abs(simulated[key] - exact[key]), 2 * width, (scenario['label'], key))

    def test_a_mode_is_required_and_exclusive(self):
        self.assertIn('check', sim.MODES)
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            sim.main(['--seed', '1'])

    def test_required_parameters_have_no_defaults(self):
        for drop in ('--seed', '--prompts', '--classes', '--pass-share'):
            argv = list(self.ARGS)
            i = argv.index(drop)
            del argv[i:i + 2]
            with self.subTest(drop=drop):
                self.assertIn(drop, self._err(argv))


GATE_A_PARAMS = {'seed': 7, 'replicates': 200, 'prompts': 100, 'classes': 7, 'threshold': 0.8,
                 'alpha': [0.05, 0.025, 0.1], 'tau': [0.04, 0.05], 'alternative': [0.9, 0.95],
                 'tolerance': 0.01, 'rho': [0.41, 0.81], 'class_share': [0, 0.5], 'null_rho': [0.01]}


def gate_a_argv(**overrides):
    values = dict(GATE_A_PARAMS, **overrides)
    argv = ['--gate-a']
    for key, value in values.items():
        argv.append('--' + key.replace('_', '-'))
        argv += [str(v) for v in value] if isinstance(value, list) else [str(value)]
    return argv


class GateAThresholdTests(unittest.TestCase):
    def test_critical_counts_follow_the_spec_arithmetic(self):
        # OD-1: 87/100 passes at alpha 0.05 (0.8013), 89/100 at 0.025 (0.8117); 86/100 at 0.10.
        self.assertEqual(sim.critical_passing(100, 0.05, 0.8), 87)
        self.assertEqual(sim.critical_passing(100, 0.025, 0.8), 89)
        self.assertEqual(sim.critical_passing(100, 0.10, 0.8), 86)
        # OD-2 (a): tau 0.04 fails the gate at one 0/3 prompt at alpha 0.05 and 0.025, tolerates one at 0.10.
        self.assertEqual(sim.max_zero_prompts(100, 0.05, 0.04), 0)
        self.assertEqual(sim.max_zero_prompts(100, 0.025, 0.04), 0)
        self.assertEqual(sim.max_zero_prompts(100, 0.10, 0.04), 1)
        self.assertEqual(sim.max_zero_prompts(100, 0.05, 0.02), -1)
        self.assertIsNone(sim.critical_passing(5, 0.05, 0.99))

    def test_exact_independent_type_one_error(self):
        for alpha, x in ((0.05, 87), (0.025, 89), (0.10, 86)):
            exact = sim.exact_lower_bound_rejection(100, alpha, 0.8, 0.8)
            self.assertAlmostEqual(exact, stats.binom_sf(x, 100, 0.8), places=12)
            self.assertLessEqual(exact, alpha)

    def test_class_rule(self):
        self.assertTrue(sim.class_rule([2, 1, 0, 3], [0, 0, 1, 1], 3))      # each class has 1 of 2 passing
        self.assertFalse(sim.class_rule([2, 1, 1, 0, 3, 3], [0, 0, 0, 0, 1, 1], 3))  # class 0: 1 of 4
        self.assertTrue(sim.class_rule([3, 3, 3, 0, 1, 2], [0, 0, 0, 0, 1, 1], 3))   # class 0: 3 of 4


class GateAVerdictTests(unittest.TestCase):
    def test_met_needs_every_component(self):
        self.assertTrue(sim.gate_a_met(87, 0, True, 87, 0))
        self.assertFalse(sim.gate_a_met(86, 0, True, 87, 0))
        self.assertFalse(sim.gate_a_met(95, 1, True, 87, 0))
        self.assertFalse(sim.gate_a_met(95, 0, False, 87, 0))
        self.assertFalse(sim.gate_a_met(100, 0, True, None, 0))

    def test_independent_boundary_rejection_agrees_with_the_exact_binomial(self):
        params = dict(GATE_A_PARAMS, repetitions=3, mc_alpha=0.01, alpha=[0.05])
        cell = sim.gate_a_cell(seed=3, rho=0.41, class_share=0.0, truth='boundary', target=0.8, params=params,
                               replicates=4000)
        row = cell['byAlpha']['0.05']['lowerBound']
        se = math.sqrt(row['exactRejection'] * (1 - row['exactRejection']) / 4000)
        self.assertLess(abs(row['rejection'] - row['exactRejection']), 4 * se)


class GateAAssessmentTests(unittest.TestCase):
    def test_independent_rejection_above_alpha_beyond_simulation_error_fails(self):
        kw = {'replicates': 10000, 'alpha': 0.05, 'mc_alpha': 0.01}
        self.assertTrue(sim.assess_independent(rejections=480, covered=9520, **kw)['ok'])
        self.assertFalse(sim.assess_independent(rejections=600, covered=9400, **kw)['ok'])
        self.assertFalse(sim.assess_independent(rejections=480, covered=9520, exact=0.051, **kw)['ok'])
        self.assertTrue(sim.assess_independent(rejections=None, covered=9480, **kw)['ok'])
        self.assertFalse(sim.assess_independent(rejections=None, covered=9300, **kw)['ok'])

    def test_rate_assessment(self):
        r = sim.assess_rate(60, 1000, limit=0.05, upper=True, mc_alpha=0.01)
        self.assertFalse(r['within'])
        self.assertTrue(r['borderline'])
        self.assertFalse(r['shownOutside'])
        self.assertTrue(sim.assess_rate(120, 1000, limit=0.05, upper=True, mc_alpha=0.01)['shownOutside'])
        self.assertTrue(sim.assess_rate(900, 1000, limit=0.95, upper=False, mc_alpha=0.01)['shownOutside'])

    def test_clustered_tolerance(self):
        kw = {'replicates': 10000, 'alpha': 0.05, 'tolerance': 0.01, 'mc_alpha': 0.01}
        ok = sim.assess_clustered(rejections=590, covered=9410, **kw)
        self.assertTrue(ok['withinTolerance'])
        self.assertFalse(ok['fallbackRequired'])
        self.assertIn('interval', ok['typeOneError'])
        low_coverage = sim.assess_clustered(rejections=500, covered=9300, **kw)
        self.assertTrue(low_coverage['fallbackRequired'])
        self.assertTrue(sim.assess_clustered(rejections=None, covered=9300, **kw)['fallbackRequired'])
        self.assertFalse(sim.assess_clustered(rejections=None, covered=9500, **kw)['fallbackRequired'])
        self.assertTrue(sim.assess_clustered(rejections=700, covered=9500, **kw)['fallbackRequired'])
        bad = sim.assess_clustered(rejections=700, covered=9300, **kw)
        self.assertFalse(bad['withinTolerance'])
        self.assertTrue(bad['fallbackRequired'])


class GateAModeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        out = io.StringIO()
        with redirect_stdout(out):
            sim.main(gate_a_argv())
        cls.record = json.loads(out.getvalue())
        cls.result = cls.record['results']['gate-a']

    def test_record_shape(self):
        self.assertEqual(self.record['mode'], 'gate-a')
        self.assertIn('code', self.record)
        cells = self.result['scenarios']
        # rho x class share x (boundary + 2 alternatives), plus null rho x class share conjunctive-null cells
        self.assertEqual(len(cells), 2 * 2 * 3 + 1 * 2)
        for cell in cells:
            self.assertRegex(cell['drawsDigest'], r'^sha256:[0-9a-f]{64}$')
            self.assertEqual(sorted(cell['byAlpha']), ['0.025', '0.05', '0.1'])

    def test_independent_boundary_matches_the_exact_binomial(self):
        for cell in self.result['scenarios']:
            if cell['truth'] != 'boundary' or cell['classShare'] != 0:
                continue
            for alpha, row in cell['byAlpha'].items():
                lo, hi = row['lowerBound']['rejectionInterval']
                self.assertLessEqual(lo, row['lowerBound']['exactRejection'])
                self.assertLessEqual(row['lowerBound']['exactRejection'], hi)
                self.assertIn('ok', row['assessment'])

    def test_every_cell_carries_its_assessment(self):
        for cell in self.result['scenarios']:
            for row in cell['byAlpha'].values():
                key = 'withinTolerance' if cell['classShare'] > 0 else 'ok'
                self.assertIn(key, row['assessment'])
                self.assertIn('coverage', row['assessment'])
                self.assertEqual('typeOneError' in row['assessment'], cell['truth'] != 'alternative')
                if cell['truth'] == 'conjunctive-null':
                    for conj in row['conjunctive'].values():
                        self.assertIn('within', conj['assessment'])

    def test_clustering_inflates_the_boundary_rejection(self):
        def rejection(share):
            return [c['byAlpha']['0.05']['lowerBound']['rejection'] for c in self.result['scenarios']
                    if c['truth'] == 'boundary' and c['classShare'] == share]
        for independent, clustered in zip(rejection(0), rejection(0.5)):
            self.assertGreater(clustered, independent + 0.05)

    def test_conjunction_never_exceeds_its_components_and_power_grows(self):
        for cell in self.result['scenarios']:
            for row in cell['byAlpha'].values():
                lb = row['lowerBound']['rejection']
                for conj in row['conjunctive'].values():
                    self.assertLessEqual(conj['met'], min(lb, cell['classRulePass']) + 1e-12)
        for rho in (0.41, 0.81):
            for share in (0, 0.5):
                power = {c['target']: c['byAlpha']['0.05']['lowerBound']['rejection'] for c in self.result['scenarios']
                         if c['rho'] == rho and c['classShare'] == share and c['truth'] != 'conjunctive-null'}
                self.assertGreater(power[0.95], power[0.8] + 0.2, (rho, share))

    def test_alpha_options_share_draws_and_order_by_strictness(self):
        for cell in self.result['scenarios']:
            rej = {a: r['lowerBound']['rejection'] for a, r in cell['byAlpha'].items()}
            self.assertLessEqual(rej['0.025'], rej['0.05'])
            self.assertLessEqual(rej['0.05'], rej['0.1'])

    def test_summary_lists_scenarios_needing_the_fallback(self):
        summary = self.result['summary']
        self.assertIn('fallbackRequired', summary)
        self.assertIn('independentOk', summary)
        for item in summary['fallbackRequired']:
            self.assertGreater(item['classShare'], 0)
        self.assertEqual(len(summary['conjunctiveNull']), 2 * 3 * 2)   # class shares x alphas x taus

    def test_deterministic(self):
        out = io.StringIO()
        with redirect_stdout(out):
            sim.main(gate_a_argv())
        self.assertEqual(json.loads(out.getvalue())['results'], self.record['results'])

    def test_required_options(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        empty = Path(tmp.name) / 'empty.json'
        empty.write_text('{}')
        for drop in ('alpha', 'tau', 'threshold', 'tolerance', 'alternative', 'classes', 'null_rho'):
            values = dict(GATE_A_PARAMS)
            del values[drop]
            argv = ['--gate-a', '--params', str(empty)]
            for key, value in values.items():
                argv.append('--' + key.replace('_', '-'))
                argv += [str(v) for v in value] if isinstance(value, list) else [str(value)]
            with self.subTest(drop=drop), redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()), \
                    self.assertRaises(SystemExit):
                sim.main(argv)

    def test_alternatives_must_exceed_the_threshold(self):
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            sim.main(gate_a_argv(alternative=[0.75]))


def assert_replays(test, actual, expected, path='cell'):
    """Exact on structure, strings, integers, booleans and digests; floats to a relative 1e-9, because libm (log,
    lgamma, exp) may differ in the last bits across platforms while the seeded draws and counts do not."""
    if isinstance(expected, dict):
        test.assertEqual(sorted(actual), sorted(expected), path)
        for key in expected:
            assert_replays(test, actual[key], expected[key], f'{path}.{key}')
    elif isinstance(expected, list):
        test.assertEqual(len(actual), len(expected), path)
        for i, (a, e) in enumerate(zip(actual, expected)):
            assert_replays(test, a, e, f'{path}[{i}]')
    elif isinstance(expected, float) and not isinstance(expected, bool):
        test.assertTrue(math.isclose(actual, expected, rel_tol=1e-9, abs_tol=1e-12), (path, actual, expected))
    else:
        test.assertEqual(actual, expected, path)


class GateAEvidenceTests(unittest.TestCase):
    PATH = Path(__file__).resolve().parents[1] / 'specs/090-lightning-evaluation-v2/evidence/sim-gate-a.json'
    PARAMS = PATH.with_name('sim-gate-a-params.json')

    def test_committed_record_matches_its_parameters(self):
        record = json.loads(self.PATH.read_text())
        params = json.loads(self.PARAMS.read_text())
        self.assertEqual(record['schema'], sim.SCHEMA)
        self.assertEqual(record['mode'], 'gate-a')
        self.assertEqual(record['seed'], params['seed'])
        self.assertEqual(record['params']['path'], 'specs/090-lightning-evaluation-v2/evidence/sim-gate-a-params.json')
        self.assertRegex(record['code']['commit'], r'^[0-9a-f]{40}$')
        self.assertFalse(record['code']['dirty'])
        self.assertEqual(record['params']['sha256'], 'sha256:' + __import__('hashlib').sha256(
            self.PARAMS.read_bytes()).hexdigest())
        for key, value in params.items():
            if key != 'seed':
                self.assertEqual(record['parameters'][key], value, key)

    def test_committed_cells_replay(self):
        record = json.loads(self.PATH.read_text())
        params = record['parameters']
        cells = record['results']['gate-a']['scenarios']
        picks = [cells[0], next(c for c in cells if c['truth'] == 'boundary' and c['classShare'] > 0)]
        for cell in picks:
            with self.subTest(truth=cell['truth'], share=cell['classShare']):
                replayed = sim.gate_a_cell(seed=record['seed'], rho=cell['rho'], class_share=cell['classShare'],
                                           truth=cell['truth'], target=cell['target'], params=params,
                                           replicates=params['replicates'])
                assert_replays(self, replayed, cell)


ALL_FAIL_PARAMS = {'seed': 5, 'replicates': 200, 'prompts': 100, 'classes': 7, 'alpha': [0.05, 0.025, 0.1],
                   'tau': [0.04, 0.05], 'theta': [0.01, 0.04, 0.08], 'tolerance': 0.01, 'rho': [0.41],
                   'class_share': [0, 0.5], 'strong': [0.95], 'defect_rate': [0.02, 0.03],
                   'defect_background': [0.95]}


def all_fail_argv(**overrides):
    values = dict(ALL_FAIL_PARAMS, **overrides)
    argv = ['--all-fail']
    for key, value in values.items():
        if value is None:
            continue
        argv.append('--' + key.replace('_', '-'))
        argv += [str(v) for v in value] if isinstance(value, list) else [str(value)]
    return argv


class AllFailExactTests(unittest.TestCase):
    def test_exact_coverage_matches_a_direct_sum(self):
        for alpha in (0.05, 0.025, 0.1):
            for theta in (0.005, 0.02, 0.0295, 0.05, 0.1):
                ub = [stats.all_fail_upper_bound(z, 100, alpha) for z in range(101)]
                direct = math.fsum(math.comb(100, z) * theta ** z * (1 - theta) ** (100 - z)
                                   for z in range(101) if ub[z] >= theta)
                with self.subTest(alpha=alpha, theta=theta):
                    exact = sim.exact_all_fail_coverage(100, alpha, theta)
                    self.assertAlmostEqual(exact, direct, places=12)
                    self.assertGreaterEqual(exact, 1 - alpha - 1e-12)

    def test_exact_pass_probability(self):
        # tau 0.04 at alpha 0.05 passes only with no 0/3 prompt: (1 - theta)^100.
        self.assertAlmostEqual(sim.exact_all_fail_pass(100, 0.05, 0.04, 0.02), 0.98 ** 100, places=12)
        self.assertAlmostEqual(sim.exact_all_fail_pass(100, 0.05, 0.05, 0.02),
                               stats.binom_cdf(1, 100, 0.02), places=12)
        self.assertEqual(sim.exact_all_fail_pass(100, 0.05, 0.02, 0.01), 0.0)
        # At theta = tau the pass probability is the type I error and stays at or below alpha.
        for alpha in (0.05, 0.025, 0.1):
            for tau in (0.04, 0.05):
                self.assertLessEqual(sim.exact_all_fail_pass(100, alpha, tau, tau), alpha)


class DefectTests(unittest.TestCase):
    def test_defect_prompts_are_all_fail_and_seeded(self):
        pool = sim.Pool(mean=0.99, rho=0.41)
        a = sim.draw_replicate(pool, seed=1, label='d', index=0, prompts=100, classes=7, defect_rate=0.3)
        b = sim.draw_replicate(pool, seed=1, label='d', index=0, prompts=100, classes=7, defect_rate=0.3)
        clean = sim.draw_replicate(pool, seed=1, label='d', index=0, prompts=100, classes=7)
        self.assertEqual(a, b)
        self.assertEqual(len(a.defective), 100)
        self.assertTrue(10 < sum(a.defective) < 50)
        for c, bad in zip(a.counts, a.defective):
            if bad:
                self.assertEqual(c, 0)
        self.assertEqual(clean.defective, (False,) * 100)
        self.assertNotEqual(sim.draws_digest([a]), sim.draws_digest([clean]))

    def test_defect_rate_is_validated(self):
        pool = sim.Pool(mean=0.9, rho=0.41)
        for rate in (-0.1, 1.0, float('nan')):
            with self.subTest(rate=rate), self.assertRaises(ValueError):
                sim.draw_replicate(pool, seed=1, label='d', index=0, prompts=10, classes=2, defect_rate=rate)

    def test_defect_theta(self):
        pool = sim.pool_for_pass_share(0.95, rho=0.41)
        self.assertAlmostEqual(sim.defect_theta(pool, 0.02, 3), 0.02 + 0.98 * pool.all_fail_rate(3), places=12)


class AllFailModeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        out = io.StringIO()
        with redirect_stdout(out):
            sim.main(all_fail_argv())
        cls.record = json.loads(out.getvalue())
        cls.result = cls.record['results']['all-fail']

    def cells(self, kind):
        return [c for c in self.result['scenarios'] if c['kind'] == kind]

    def test_record_shape(self):
        self.assertEqual(self.record['mode'], 'all-fail')
        self.assertRegex(self.record['platform'], r'^[a-z0-9_]+-[a-z0-9_]+$')
        self.assertEqual(len(self.cells('theta')), 3 * 2)
        self.assertEqual(len(self.cells('strong')), 1 * 2)
        self.assertEqual(len(self.cells('defect')), 2 * 1 * 2)
        for cell in self.result['scenarios']:
            self.assertRegex(cell['drawsDigest'], r'^sha256:[0-9a-f]{64}$')
            self.assertEqual(sorted(cell['byAlpha']), ['0.025', '0.05', '0.1'])

    def test_independent_cells_agree_with_their_exact_values(self):
        n = ALL_FAIL_PARAMS['replicates']
        def close(rate, exact):
            return abs(rate - exact) <= 5 * math.sqrt(exact * (1 - exact) / n) + 1 / n
        for cell in self.result['scenarios']:
            if cell['classShare'] != 0:
                continue
            for row in cell['byAlpha'].values():
                self.assertTrue(close(row['coverage']['rate'], row['coverage']['exact']))
                for tau in row['byTau'].values():
                    self.assertTrue(close(tau['pass']['rate'], tau['pass']['exact']))

    def test_boundary_cell_is_a_null(self):
        cell = next(c for c in self.cells('theta') if c['target'] == 0.04 and c['classShare'] == 0)
        entry = cell['byAlpha']['0.05']['byTau']['0.04']
        self.assertTrue(entry['nullTrue'])
        self.assertIn('falsePass', entry)

    def test_assessments(self):
        for cell in self.result['scenarios']:
            for row in cell['byAlpha'].values():
                self.assertIn('withinTolerance' if cell['classShare'] > 0 else 'ok', row['assessment'])
                for key, tau in row['byTau'].items():
                    nominal = cell['target'] if cell['kind'] == 'theta' else cell['theta']
                    self.assertEqual(tau['nullTrue'], nominal >= float(key))
                    self.assertEqual('falsePass' in tau, tau['nullTrue'])

    def test_clustering_lowers_coverage_at_small_theta(self):
        def coverage(share):
            return next(c for c in self.cells('theta') if c['target'] == 0.04 and c['classShare'] == share
                        )['byAlpha']['0.05']['coverage']['rate']
        self.assertLess(coverage(0.5), coverage(0))

    def test_defect_detection_is_one_minus_pass(self):
        for cell in self.cells('defect'):
            for row in cell['byAlpha'].values():
                for tau in row['byTau'].values():
                    self.assertAlmostEqual(tau['detection'], 1 - tau['pass']['rate'], places=12)

    def test_defect_detection_carries_its_baseline(self):
        for row in self.result['summary']['defectDetection']:
            self.assertLessEqual(row['baselineFailure'], row['detection'] + 0.05)
            if row['attributable'] is not None:
                self.assertLessEqual(row['attributable'], 1 + 1e-12)
                expected = (row['detection'] - row['baselineFailure']) / (1 - row['baselineFailure'])
                self.assertAlmostEqual(row['attributable'], expected, places=9)

    def test_defect_background_needs_a_baseline(self):
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            sim.main(all_fail_argv(defect_background=[0.9]))

    def test_od2_implication_reports_strong_arms_per_tau(self):
        rows = self.result['summary']['od2Implication']['strongArms']
        self.assertEqual({r['tau'] for r in rows}, {'0.04', '0.05'})
        for r in rows:
            self.assertIn('allFailPass', r)
        pairs = {}
        for r in rows:
            pairs.setdefault((r['alpha'], r['rho'], r['classShare'], r['passShare']), {})[r['tau']] = r['allFailPass']
        for values in pairs.values():
            self.assertLessEqual(values['0.04'], values['0.05'] + 1e-12)

    def test_deterministic(self):
        out = io.StringIO()
        with redirect_stdout(out):
            sim.main(all_fail_argv())
        self.assertEqual(json.loads(out.getvalue())['results'], self.record['results'])

    def test_required_options(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        empty = Path(tmp.name) / 'empty.json'
        empty.write_text('{}')
        for drop in ('alpha', 'tau', 'theta', 'tolerance', 'strong', 'defect_rate', 'defect_background', 'classes'):
            argv = all_fail_argv(**{drop: None}) + ['--params', str(empty)]
            with self.subTest(drop=drop), redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()), \
                    self.assertRaises(SystemExit):
                sim.main(argv)


class AllFailEvidenceTests(unittest.TestCase):
    PATH = Path(__file__).resolve().parents[1] / 'specs/090-lightning-evaluation-v2/evidence/sim-all-fail.json'
    PARAMS = PATH.with_name('sim-all-fail-params.json')

    def test_committed_summary_follows_its_cells(self):
        result = json.loads(self.PATH.read_text())['results']['all-fail']
        cells, summary = result['scenarios'], result['summary']
        for alpha, ok in summary['independentOk'].items():
            self.assertEqual(ok, all(c['byAlpha'][alpha]['assessment']['ok'] for c in cells if c['classShare'] == 0))
        flagged = {(f['alpha'], f['kind'], f['target'], f['rho'], f['classShare']) for f in summary['fallbackRequired']}
        expected = {(a, c['kind'], c['target'], c['rho'], c['classShare']) for c in cells if c['classShare'] > 0
                    for a, row in c['byAlpha'].items() if row['assessment']['fallbackRequired']}
        self.assertEqual(flagged, expected)
        boundary = [c for c in cells if c['kind'] == 'theta' and c['target'] in (0.04, 0.05)]
        for c in boundary:
            self.assertTrue(c['byAlpha']['0.05']['byTau'][repr(c['target'])]['nullTrue'])

    def test_committed_record_matches_its_parameters(self):
        record = json.loads(self.PATH.read_text())
        params = json.loads(self.PARAMS.read_text())
        self.assertEqual(record['mode'], 'all-fail')
        self.assertEqual(record['seed'], params['seed'])
        self.assertRegex(record['code']['commit'], r'^[0-9a-f]{40}$')
        self.assertFalse(record['code']['dirty'])
        self.assertEqual(record['params']['path'], 'specs/090-lightning-evaluation-v2/evidence/sim-all-fail-params.json')
        self.assertEqual(record['params']['sha256'], 'sha256:' + __import__('hashlib').sha256(
            self.PARAMS.read_bytes()).hexdigest())
        for key, value in params.items():
            if key != 'seed':
                self.assertEqual(record['parameters'][key], value, key)

    def test_committed_cells_replay(self):
        record = json.loads(self.PATH.read_text())
        params = record['parameters']
        cells = record['results']['all-fail']['scenarios']
        picks = [next(c for c in cells if c['kind'] == 'theta' and c['classShare'] == 0),
                 next(c for c in cells if c['kind'] == 'theta' and c['classShare'] > 0),
                 next(c for c in cells if c['kind'] == 'theta' and c['target'] == 0.075 and c['classShare'] == 0),
                 next(c for c in cells if c['kind'] == 'theta' and c['target'] == 0.04 and c['classShare'] == 0.5),
                 next(c for c in cells if c['kind'] == 'defect')]
        for cell in picks:
            with self.subTest(kind=cell['kind'], share=cell['classShare'], target=cell['target']):
                replayed = sim.all_fail_cell(seed=record['seed'], rho=cell['rho'], class_share=cell['classShare'],
                                             kind=cell['kind'], target=cell['target'],
                                             defect_rate=cell['defectRate'], params=params,
                                             replicates=params['replicates'])
                assert_replays(self, replayed, cell)



# --- selection (T006) ---------------------------------------------------------------------------------------------

SELECTION_PARAMS = {'seed': 3, 'replicates': 60, 'test_replicates': 300, 'rho': [0.41], 'correlation': [0.5],
                    'incumbent_share': 0.8, 'challengers': 10, 'margin': 0.02, 'target_gap': 0.1, 'epsilon': 0.02,
                    'test_margin': [0.0, 0.02], 'family_alpha': 0.05, 'max_challengers': 3, 'max_candidates': 10,
                    'power': 0.8, 'cost_ratio': 8, 'cap': [1500, 6000], 'gamma': [0.0, 0.001], 'race_alpha': 0.05,
                    'race_batch': 10, 'baseline_prompts': 5, 'scenario': ['null', 'target']}


def selection_argv(**overrides):
    values = dict(SELECTION_PARAMS, **overrides)
    argv = ['--selection']
    for key, value in values.items():
        if value is None:
            continue
        argv.append('--' + key.replace('_', '-'))
        argv += [str(v) for v in value] if isinstance(value, list) else [str(value)]
    return argv


def selection_params(**overrides):
    parser = sim.build_parser()
    return vars(parser.parse_args(selection_argv(**overrides)))


class CandidateModelTests(unittest.TestCase):
    def test_calibration_hits_the_shares_and_rho(self):
        for rho in (0.41, 0.81):
            model = sim.candidate_model(rho=rho, correlation=0.5, incumbent_share=0.8, advantages=[0.12, 0.0, -0.1])
            self.assertAlmostEqual(model.within_prompt_correlation(0), rho, places=6)
            for j, share in enumerate((0.8, 0.92, 0.8, 0.7)):
                self.assertAlmostEqual(model.pass_share(j), share, places=9)
            self.assertEqual(model.locations[0], model.locations[2])

    def test_discordance_bounds_the_advantage_and_matches_draws(self):
        model = sim.candidate_model(rho=0.52, correlation=0.5, incumbent_share=0.8, advantages=[0.12])
        q = model.discordance(1, 0)
        self.assertGreaterEqual(q, 0.12)
        self.assertAlmostEqual(model.discordance(0, 1), q, places=12)
        # Seeded draws of majority pass agree with the exact discordance within simulation error.
        draws = sim.SelectionDraws(model, seed=9, label='check', index=0, repetitions=3, confirmation=4000,
                                   baseline_prompts=5)
        differ = sum(1 for row in draws.confirmation if (row[0] >= 2) != (row[1] >= 2))
        lo, hi = sim.mc_interval(differ, 4000, 0.001)
        self.assertLessEqual(lo, q)
        self.assertLessEqual(q, hi)
        # Pairing: a shared prompt difficulty makes discordance smaller than for independent prompts.
        independent = 0.8 * (1 - 0.92) + 0.92 * (1 - 0.8)
        self.assertLess(q, independent)
        self.assertLess(sim.candidate_model(rho=0.52, correlation=0.9, incumbent_share=0.8,
                                            advantages=[0.12]).discordance(1, 0), q)

    def test_scenarios(self):
        self.assertEqual(sim.scenario_advantages('null', 3, 0.02, 0.12), [0.0, 0.0, 0.0])
        self.assertEqual(sim.scenario_advantages('margin', 3, 0.02, 0.12), [0.02, 0.0, 0.0])
        self.assertEqual(sim.scenario_advantages('target', 3, 0.02, 0.12), [0.12, 0.0, 0.0])
        spread = sim.scenario_advantages('spread', 5, 0.02, 0.12)
        self.assertAlmostEqual(spread[0], -0.12)
        self.assertAlmostEqual(spread[-1], 0.12)
        with self.assertRaises(ValueError):
            sim.scenario_advantages('best', 3, 0.02, 0.12)


class SelectionDrawTests(unittest.TestCase):
    def setUp(self):
        self.model = sim.candidate_model(rho=0.41, correlation=0.5, incumbent_share=0.8, advantages=[0.12, 0.0])

    def draws(self, index=0, seed=1):
        return sim.SelectionDraws(self.model, seed=seed, label='t', index=index, repetitions=3, confirmation=20,
                                  baseline_prompts=5)

    def test_lazy_elimination_draws_do_not_depend_on_request_order(self):
        a, b = self.draws(), self.draws()
        a.elimination_counts(30)
        b.elimination_counts(5)
        b.elimination_counts(12)
        b.elimination_counts(30)
        self.assertEqual(a.outcomes(), b.outcomes())
        self.assertNotEqual(self.draws(seed=2).outcomes(), a.outcomes())
        self.assertNotEqual(self.draws(index=1).outcomes(), self.draws().outcomes())

    def test_shapes(self):
        d = self.draws()
        self.assertEqual(len(d.confirmation), 20)
        self.assertTrue(all(len(row) == 3 and all(0 <= c <= 3 for c in row) for row in d.confirmation))
        self.assertEqual([len(row) for row in d.baseline], [5, 5, 5])
        self.assertTrue(all(c in (0, 1) for row in d.baseline for c in row))
        self.assertEqual(sorted(d.order), [1, 2])


class SimSelectionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        out = io.StringIO()
        with redirect_stdout(out):
            sim.main(selection_argv())
        cls.record = json.loads(out.getvalue())
        cls.result = cls.record['results']['selection']

    def cell(self, scenario, cap):
        return next(c for c in self.result['scenarios'] if c['scenario'] == scenario and c['cap'] == cap)

    def test_paired_beats_n5(self):
        """SC-012: paired selection picks an epsilon-good candidate at least as often as top-1 of n = 5."""
        cell = self.cell('target', 6000)
        baseline = cell['baseline']['epsilonGood']['rate']
        for key in ('halving/b', 'sysr/b', 'racing/b', 'halving/a/gamma=0.001'):
            with self.subTest(option=key):
                self.assertGreater(cell['options'][key]['epsilonGood']['rate'], baseline)
        rows = [r for r in self.result['summary']['h1'] if r['cap'] == 6000]
        self.assertEqual(len(rows), len(cell['options']))
        for row in rows:
            self.assertEqual(row['atLeastN5'], row['paired'] >= row['n5'])

    def test_record_shape(self):
        options = {f'{rule}/{test}' for rule in ('halving', 'sysr', 'racing')
                   for test in ('a/gamma=0.0', 'a/gamma=0.001', 'b')}
        for cell in self.result['scenarios']:
            self.assertEqual(set(cell['options']) | set(cell['refused']), options)
            self.assertEqual(len(cell['passShares']), 11)
            if cell['options']:
                self.assertRegex(cell['drawsDigest'], r'^sha256:[0-9a-f]{64}$')
        self.assertEqual(len(self.result['confirmationTests']), 2 * 2)

    def test_a_cap_below_the_sized_slice_is_refused_with_the_needed_size(self):
        """REQ-041: no default, no shrinking: every option is refused and none is simulated."""
        cell = self.cell('null', 1500)
        self.assertEqual(cell['options'], {})
        n = cell['sizing']['confirmationPrompts']
        for refusal in cell['refused'].values():
            self.assertEqual(refusal, {'code': 'cap-below-confirmation-slice', 'needed': 4 * n * 3})
        self.assertTrue(any(r['cap'] == 1500 for r in self.result['summary']['refused']))

    def test_family_wise_false_replacement_is_controlled(self):
        cell = self.cell('null', 6000)
        for key, option in cell['options'].items():
            with self.subTest(option=key):
                self.assertEqual(option['falseReplacement'], option['replaced'])
                self.assertLess(option['falseReplacement']['interval'][0], 0.05)
                self.assertEqual(option['epsilonGood']['rate'], 1.0)   # every candidate is as good as the best

    def test_exact_tests_hold_their_size(self):
        for t in self.result['confirmationTests']:
            if t['truth'] != 'boundary':
                continue
            exact = ['a/gamma=0.0', 'a/gamma=0.001'] + (['b', 'c'] if t['margin'] == 0 else [])
            for name in exact:
                with self.subTest(margin=t['margin'], test=name):
                    self.assertFalse(t['byTest'][name]['holmWorstCase']['assessment']['shownOutside'])
            self.assertEqual('c' in t['byTest'], t['margin'] == 0)

    def test_summary_follows_the_cells_after_a_json_round_trip(self):
        rebuilt = sim.selection_summary(self.result['confirmationTests'], self.result['scenarios'])
        self.assertEqual(rebuilt, self.result['summary'])
        levels = {row['levelName'] for row in self.result['summary']['testSize']}
        self.assertEqual(levels, {'holmWorstCase', 'single'})

    def test_power_orders_the_tests(self):
        for t in self.result['confirmationTests']:
            if t['truth'] != 'alternative':
                continue
            power = {k: v['holmWorstCase']['rate'] for k, v in t['byTest'].items()}
            self.assertLessEqual(power['a/gamma=0.0'], power['a/gamma=0.001'])
            self.assertLessEqual(power['a/gamma=0.001'], power['b'] + 0.02)

    def test_deterministic(self):
        out = io.StringIO()
        with redirect_stdout(out):
            sim.main(selection_argv(scenario=['target'], cap=[6000], replicates=5, test_replicates=5))
        first = json.loads(out.getvalue())['results']
        out = io.StringIO()
        with redirect_stdout(out):
            sim.main(selection_argv(scenario=['target'], cap=[6000], replicates=5, test_replicates=5))
        self.assertEqual(json.loads(out.getvalue())['results'], first)

    def test_required_options(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        empty = Path(tmp.name) / 'empty.json'
        empty.write_text('{}')
        for drop in ('margin', 'target_gap', 'epsilon', 'family_alpha', 'max_challengers', 'power', 'cap', 'gamma',
                     'challengers', 'correlation'):
            argv = selection_argv(**{drop: None}) + ['--params', str(empty)]
            with self.subTest(drop=drop), redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()), \
                    self.assertRaises(SystemExit):
                sim.main(argv)
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            sim.main(selection_argv(challengers=11) + ['--params', str(empty)])


class SelectionEvidenceTests(unittest.TestCase):
    PATH = Path(__file__).resolve().parents[1] / 'specs/090-lightning-evaluation-v2/evidence/sim-selection.json'
    PARAMS = PATH.with_name('sim-selection-params.json')

    @classmethod
    def setUpClass(cls):
        cls.record = json.loads(cls.PATH.read_text())
        cls.result = cls.record['results']['selection']

    def test_committed_record_matches_its_parameters(self):
        params = json.loads(self.PARAMS.read_text())
        self.assertEqual(self.record['schema'], sim.SCHEMA)
        self.assertEqual(self.record['mode'], 'selection')
        self.assertEqual(self.record['seed'], params['seed'])
        self.assertRegex(self.record['code']['commit'], r'^[0-9a-f]{40}$')
        self.assertFalse(self.record['code']['dirty'])
        self.assertEqual(self.record['params']['path'],
                         'specs/090-lightning-evaluation-v2/evidence/sim-selection-params.json')
        self.assertEqual(self.record['params']['sha256'], 'sha256:' + __import__('hashlib').sha256(
            self.PARAMS.read_bytes()).hexdigest())
        for key, value in params.items():
            if key != 'seed':
                self.assertEqual(self.record['parameters'][key], value, key)

    def test_committed_summary_follows_its_cells(self):
        result = self.result
        rebuilt = sim.selection_summary(result['confirmationTests'], result['scenarios'])
        self.assertEqual(rebuilt, result['summary'])

    def test_committed_cells_replay(self):
        params = self.record['parameters']
        tests = self.result['confirmationTests']
        pick = next(t for t in tests if t['truth'] == 'boundary' and t['margin'] > 0)
        replayed = sim.confirmation_test_cell(seed=self.record['seed'], rho=pick['rho'],
                                              correlation=pick['correlation'], margin=pick['margin'],
                                              truth=pick['truth'], params=params,
                                              replicates=params['test_replicates'])
        assert_replays(self, replayed, pick)
        # The cheapest simulated selection cell: the smallest cap at which some option runs.
        cells = [c for c in self.result['scenarios'] if c['options']]
        cell = min(cells, key=lambda c: (c['cap'], c['sizing']['repetitions'], c['scenario'] != 'null'))
        replayed = sim.selection_cell(seed=self.record['seed'], rho=cell['rho'], correlation=cell['correlation'],
                                      scenario=cell['scenario'], cap=cell['cap'], params=params,
                                      replicates=params['replicates'])
        assert_replays(self, replayed, cell)


# --- decision journal replay (T007; REQ-016, SC-021) ---------------------------------------------------------------

REPLAY_PARAMS = {'seed': 5, 'replicates': 2, 'rho': [0.41], 'correlation': [0.5], 'incumbent_share': 0.8,
                 'challengers': 10, 'margin': 0.02, 'target_gap': 0.1, 'family_alpha': 0.05, 'max_challengers': 3,
                 'max_candidates': 10, 'power': 0.8, 'cost_ratio': 8, 'cap': [1500, 6000], 'gamma': [0.0, 0.001],
                 'race_alpha': 0.05, 'race_batch': 10, 'scenario': ['null', 'target']}


def replay_argv(**overrides):
    values = {**{k: None for k in SELECTION_PARAMS}, **REPLAY_PARAMS, **overrides}
    return ['--replay'] + selection_argv(**values)[1:]


class ReplayModeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.empty = Path(cls.tmp.name) / 'empty.json'
        cls.empty.write_text('{}')
        out = io.StringIO()
        with redirect_stdout(out):
            sim.main(replay_argv() + ['--params', str(cls.empty)])
        cls.record = json.loads(out.getvalue())
        cls.result = cls.record['results']['replay']

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_every_journal_replays_identically_and_equals_the_direct_decision(self):
        summary = self.result['summary']
        self.assertTrue(summary['allIdentical'])
        self.assertTrue(summary['allMatchDirect'])
        self.assertEqual(summary['journals'], summary['selectionJournals'] + summary['eliminationJournals'])
        self.assertGreater(summary['selectionJournals'], 0)
        self.assertGreater(summary['eliminationJournals'], 0)
        self.assertEqual(sim.replay_summary(self.result['scenarios']), summary)
        for cell in self.result['scenarios']:
            if cell['cap'] == 1500:   # every option is refused at this cap: nothing to journal
                self.assertEqual(cell['options'], {})
                self.assertIsNone(cell['journalsDigest'])
                continue
            self.assertEqual(sorted(cell['eliminations']), ['halving', 'racing', 'sysr'])
            for tally in [*cell['options'].values(), *cell['eliminations'].values()]:
                self.assertEqual(tally['journals'], REPLAY_PARAMS['replicates'])
                self.assertEqual(tally['identical'], tally['journals'])
                self.assertEqual(tally['matchesDirect'], tally['journals'])

    def test_the_sample_journal_is_the_smallest_and_replays(self):
        sample = self.result['sampleJournal']
        self.assertEqual(sample['journalSha256'], sim.sel.journal_sha256(sample['journal']))
        first = sim.sel.replay_selection(sample['journal'])
        self.assertEqual(first, sim.sel.replay_selection(sample['journal']))
        self.assertEqual(first['sha256'], sample['journal']['decisionSha256'])

    def test_a_tampered_journal_is_refused(self):
        journal = self.result['sampleJournal']['journal']
        for change in ({'decisionSha256': 'sha256:' + '0' * 64}, {'seeds': {'simulation': 6, 'replicate': 0}}):
            with self.subTest(change=sorted(change)), self.assertRaises(sim.sel.SelectionError) as caught:
                sim.journal_replay({**journal, **change}, {})
            self.assertEqual(caught.exception.code, 'journal-decision-mismatch')

    def test_a_changed_recorded_outcome_is_refused_or_changes_the_decision(self):
        journal = json.loads(json.dumps(self.result['sampleJournal']['journal']))
        original = sim.sel.replay_selection(journal)['decision']
        call = journal['results'][0]
        arm, item = call['arms'][0], call['items'][0]
        call['outcomes'][arm][item] = [not v for v in call['outcomes'][arm][item]]
        try:
            replayed = sim.sel.replay_selection(journal)['decision']
        except sim.sel.SelectionError as error:
            self.assertIn(error.code, ('journal-decision-mismatch', 'journal-mismatch'))
        else:
            self.assertNotEqual(sim._decision_bytes(replayed), sim._decision_bytes(original))

    def test_the_same_seed_gives_the_same_record(self):
        out = io.StringIO()
        with redirect_stdout(out):
            sim.main(replay_argv(cap=[6000], scenario=['null']) + ['--params', str(self.empty)])
        again = json.loads(out.getvalue())['results']['replay']['scenarios'][0]
        cell = next(c for c in self.result['scenarios'] if c['cap'] == 6000 and c['scenario'] == 'null')
        self.assertEqual(again['journalsDigest'], cell['journalsDigest'])

    def test_replay_requires_its_parameters(self):
        for drop in ('cap', 'challengers', 'family_alpha', 'race_batch'):
            with self.subTest(drop=drop), redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()), \
                    self.assertRaises(SystemExit):
                sim.main(replay_argv(**{drop: None}) + ['--params', str(self.empty)])


class ReplayEvidenceTests(unittest.TestCase):
    PATH = Path(__file__).resolve().parents[1] / 'specs/090-lightning-evaluation-v2/evidence/sim-replay.json'
    PARAMS = PATH.with_name('sim-replay-params.json')

    @classmethod
    def setUpClass(cls):
        cls.record = json.loads(cls.PATH.read_text())
        cls.result = cls.record['results']['replay']

    def test_committed_record_matches_its_parameters(self):
        params = json.loads(self.PARAMS.read_text())
        self.assertEqual(self.record['schema'], sim.SCHEMA)
        self.assertEqual(self.record['mode'], 'replay')
        self.assertEqual(self.record['seed'], params['seed'])
        self.assertRegex(self.record['code']['commit'], r'^[0-9a-f]{40}$')
        self.assertFalse(self.record['code']['dirty'])
        self.assertEqual(self.record['params']['path'],
                         'specs/090-lightning-evaluation-v2/evidence/sim-replay-params.json')
        self.assertEqual(self.record['params']['sha256'], 'sha256:' + __import__('hashlib').sha256(
            self.PARAMS.read_bytes()).hexdigest())
        for key, value in params.items():
            if key != 'seed':
                self.assertEqual(self.record['parameters'][key], value, key)

    def test_committed_summary_follows_its_cells_and_every_journal_replayed(self):
        summary = self.result['summary']
        self.assertEqual(sim.replay_summary(self.result['scenarios']), summary)
        self.assertTrue(summary['allIdentical'])
        self.assertTrue(summary['allMatchDirect'])
        self.assertGreater(summary['selectionJournals'], 0)
        self.assertGreater(summary['eliminationJournals'], 0)

    def test_committed_sample_journal_replays_twice_identically(self):  # SC-021 on recorded bytes
        sample = self.result['sampleJournal']
        self.assertEqual(sample['journalSha256'], sim.sel.journal_sha256(sample['journal']))
        first = sim.sel.replay_selection(sample['journal'])
        second = sim.sel.replay_selection(sample['journal'])
        self.assertEqual(first, second)
        self.assertEqual(first['sha256'], sample['journal']['decisionSha256'])

    def test_committed_cell_replays(self):
        params = self.record['parameters']
        where = self.result['sampleJournal']['cell']
        cell = next(c for c in self.result['scenarios'] if all(c[k] == v for k, v in where.items()))
        replayed = sim.replay_cell(seed=self.record['seed'], params=params, replicates=params['replicates'], **where)
        self.assertEqual(replayed.pop('sampleJournal')['journal']['decisionSha256'],
                         self.result['sampleJournal']['journal']['decisionSha256'])
        assert_replays(self, replayed, cell)


# --- gate B (SPEC-091 T007) ---------------------------------------------------------------------------------------

GATE_B_PARAMS = {'seed': 11, 'replicates': 40, 'test_replicates': 300, 'rho': [0.41], 'correlation': [0.9],
                 'class_share': [0.0, 0.5], 'classes': 8, 'recall_base': 0.3, 'effect': 0.12, 'fp_base': 0.1,
                 'fp_margin': 0.1, 'eta': 0.2, 'gate_b_alpha': 0.05, 'family_alpha': 0.05, 'recall_items': [156],
                 'unnecessary_items': 60, 'recall_items_bound': 156, 'r_min': 0.6, 'f_max': 0.1,
                 'bound_recall': [0.6, 0.8], 'bound_fp': [0.1], 'tolerance': 0.01,
                 'gate_b_scenario': ['null', 'additive']}


def gate_b_argv(**overrides):
    values = dict(GATE_B_PARAMS, **overrides)
    argv = ['--gate-b']
    for key, value in values.items():
        if value is None:
            continue
        argv.append('--' + key.replace('_', '-'))
        argv += [str(v) for v in value] if isinstance(value, list) else [str(value)]
    return argv


def gate_b_params(**overrides):
    return vars(sim.build_parser().parse_args(gate_b_argv(**overrides)))


class GateBModelTests(unittest.TestCase):
    def test_cells_hit_their_rates_and_rho(self):
        params = gate_b_params()
        recall, fp = sim.gate_b_rates('interaction', params)
        model = sim.gate_b_model(rho=0.52, correlation=0.9, class_share=0.5, recall=recall, unnecessary=fp)
        self.assertAlmostEqual(sim.gate_b_icc(model), 0.52, places=6)
        for k, cell in enumerate(sim.gate_b.CELLS):
            rate = sim._normal_mean(lambda z: sim._majority(sim._PHI.cdf(model.recall[k] + model.recall_scale * z)))
            self.assertAlmostEqual(rate, recall[cell], places=9)
            rate = sim._normal_mean(lambda z: sim._any_call(sim._PHI.cdf(model.unnecessary[k] + model.unnecessary_scale * z)))
            self.assertAlmostEqual(rate, fp[cell], places=9)
        truth = sim.gate_b_truth(recall)
        self.assertAlmostEqual(truth['interaction'], 0.2)
        self.assertAlmostEqual(truth['description'], 0.12 + 0.1)
        self.assertEqual(sim.gate_b_truth(sim.gate_b_rates('null', params)[0]),
                         {'description': 0.0, 'hook': 0.0, 'interaction': 0.0})

    def test_seeded_draws_agree_with_the_rates(self):
        params = gate_b_params()
        recall, fp = sim.gate_b_rates('additive', params)
        model = sim.gate_b_model(rho=0.41, correlation=0.5, class_share=0.0, recall=recall, unnecessary=fp)
        draws = sim.gate_b_draws(model, seed=3, label='t', index=0, recall_items=4000, unnecessary_items=4000,
                                 classes=8)
        self.assertEqual(draws, sim.gate_b_draws(model, seed=3, label='t', index=0, recall_items=4000,
                                                 unnecessary_items=4000, classes=8))
        for k, cell in enumerate(sim.gate_b.CELLS):
            for kind, rule, rates in (('recall', 2, recall), ('unnecessary', 1, fp)):
                hits = sum(1 for row in draws[kind] if row[k] >= rule)
                lo, hi = sim.mc_interval(hits, 4000, 0.001)
                with self.subTest(cell=cell, kind=kind):
                    self.assertLessEqual(lo, rates[cell])
                    self.assertLessEqual(rates[cell], hi)
        # The positive-contrast share of the false-positive bound agrees with the draws too.
        plus, minus = sim.gate_b.CONTRASTS['description']
        index = {c: k for k, c in enumerate(sim.gate_b.CELLS)}
        hits = sum(1 for row in draws['unnecessary']
                   if sum(row[index[c]] >= 1 for c in plus) - sum(row[index[c]] >= 1 for c in minus) > 0)
        lo, hi = sim.mc_interval(hits, 4000, 0.001)
        self.assertLessEqual(lo, model.contrast_positive(plus, minus))
        self.assertLessEqual(model.contrast_positive(plus, minus), hi)


class GateBAnalysisTests(unittest.TestCase):
    def test_laplace_gradient_is_exact(self):
        """The analytic gradient of the Laplace log-likelihood agrees with central differences, including the
        log sigma component at a large item spread (the regime of rho 0.81)."""
        patterns = {0: 84, 1: 3, 2: 3, 4: 3, 5: 4, 6: 7, 7: 4, 8: 8, 9: 1, 10: 2, 11: 3, 12: 1, 13: 3, 14: 3, 15: 27}
        for theta in ([-0.1, 0.5, 0.6, 0.1, 1.5], [-2.05, 0.21, 0.004, -0.14, 1.25], [0.3, -0.2, 0.1, 0.0, -1.0]):
            _, grad = sim._laplace(theta, patterns)
            for a in range(5):
                up, down = list(theta), list(theta)
                up[a] += 1e-6
                down[a] -= 1e-6
                numeric = (sim._laplace(up, patterns)[0] - sim._laplace(down, patterns)[0]) / 2e-6
                with self.subTest(theta=theta, component=a):
                    self.assertAlmostEqual(grad[a], numeric, delta=1e-6 * max(1.0, abs(numeric)))

    def test_pattern_mode_is_the_root_for_every_pattern(self):
        """The safeguarded Newton finds h'(u) = 0 even for the three-call patterns at a large sigma, where a plain
        Newton step from 0 overshoots."""
        linear = [-2.2, -1.9, -2.0, -2.1]
        for sigma in (0.3, 3.5, 20.0):
            for pattern in range(16):
                ys = [(pattern >> k) & 1 for k in range(4)]
                u = sim._pattern_mode(linear, ys, sigma)
                slope = -u / sigma ** 2 + sum(y - sim._sigmoid_softplus(e + u)[0] for e, y in zip(linear, ys))
                with self.subTest(sigma=sigma, pattern=pattern):
                    self.assertAlmostEqual(slope, 0.0, delta=1e-9)

    def test_logistic_mixed_recovers_known_parameters(self):
        rng = random.Random(4)
        truth, sigma = [-0.5, 0.4, 0.2, 0.1], 1.5
        patterns = {}
        for _ in range(20000):
            u = rng.gauss(0, sigma)
            key = 0
            for k, row in enumerate(sim._GLMM_DESIGN):
                if rng.random() < 1 / (1 + math.exp(-(sum(b * x for b, x in zip(truth, row)) + u))):
                    key |= 1 << k
            patterns[key] = patterns.get(key, 0) + 1
        fit = sim.logistic_mixed(patterns)
        for estimate, se, value in zip(fit['beta'], fit['se'], truth):
            self.assertLess(abs(estimate - value), 4 * se)
        self.assertLess(abs(fit['sigma'] - sigma), 0.25)       # Laplace (glmer's default) shrinks sigma slightly
        self.assertIsNone(sim.logistic_mixed({0: 50}))          # all non-calls: no finite estimate

    def test_factorial_replay_checks_every_verdict(self):
        """The replay agrees with the simulation, and notices a different recall p-value, Holm verdict,
        false-positive verdict or interaction TOST verdict; its digest leaves out the libm-dependent floats."""
        params = gate_b_params()
        rng = random.Random(9)
        draws = {'recall': [[rng.randint(0, 3) for _ in range(4)] for _ in range(60)],
                 'unnecessary': [[rng.randint(0, 1) for _ in range(4)] for _ in range(60)]}
        result = sim.gate_b_analyse(draws, params)
        replay = sim.factorial_replay(draws, result, params)
        self.assertEqual((replay['identical'], replay['matchesSimulation']), (True, True))
        for key, change in (('recallPValues', lambda v: dict(v, description=v['description'] + 1e-15)),
                            ('analyses', lambda v: dict(v, **{'exact-mcnemar': {'description': True, 'hook': True}})),
                            ('fpNoninferior', lambda v: {n: not x for n, x in v.items()}),
                            ('tost', lambda v: dict(v, recall=not v['recall']))):
            with self.subTest(key=key):
                self.assertFalse(sim.factorial_replay(draws, dict(result, **{key: change(result[key])}),
                                                      params)['matchesSimulation'])
        self.assertEqual(sim._without_floats({'a': 1.0, 'b': [1, 0.5, True, None], 'c': {'d': 'x', 'e': 2.5}}),
                         {'b': [1, True, None], 'c': {'d': 'x'}})
        self.assertTrue(sim._positive_definite([[2.0, 1.0], [1.0, 2.0]]))
        self.assertFalse(sim._positive_definite([[1.0, 0.0], [0.0, -1.0]]))
        shipped = sim.gate_b.factorial

        def last_bits(value):   # another platform's libm: every float off in its last bits
            if isinstance(value, dict):
                return {k: last_bits(v) for k, v in value.items()}
            if isinstance(value, list):
                return [last_bits(v) for v in value]
            return value * (1 + 2e-16) if isinstance(value, float) and value else value
        with mock.patch.object(sim.gate_b, 'factorial', lambda *a, **k: last_bits(shipped(*a, **k))):
            self.assertEqual(sim.factorial_replay(draws, result, params)['exactFieldsSha256'],
                             replay['exactFieldsSha256'])

    def test_logistic_mixed_stops_where_the_value_rounds(self):
        """A replicate of the rho 0.41 null whose fit, at its optimum, gains less per step than the value's rounding:
        it converges on the Newton decrement whatever the order of the patterns (summation order once decided it), to
        the same estimates."""
        patterns = {8: 9, 9: 5, 11: 6, 14: 5, 15: 16, 0: 68, 4: 5, 1: 8, 12: 2, 2: 7, 10: 5, 7: 2, 5: 5, 6: 6, 3: 4,
                    13: 3}
        fits = [sim.logistic_mixed(patterns), sim.logistic_mixed(dict(sorted(patterns.items())))]
        self.assertTrue(all(fit is not None for fit in fits))
        for a, b in zip(fits[0]['beta'] + fits[0]['se'], fits[1]['beta'] + fits[1]['se']):
            self.assertAlmostEqual(a, b, delta=1e-8)   # the polishing Newton step
        for fit in fits:
            _, grad = sim._laplace(fit['beta'] + [math.log(fit['sigma'])], patterns)
            self.assertLess(max(abs(g) for g in grad), 1e-9)   # polished to the optimum, not where the steps stopped

    def test_logistic_mixed_on_the_sigma_bound(self):
        """Items with less spread than independence push log sigma to its lower bound: the fit stays on it, polishes
        beta alone and reports the beta block, the same in any pattern order."""
        patterns = {3: 18, 5: 16, 6: 17, 9: 22, 10: 27, 12: 20, 0: 20, 15: 5}
        fits = [sim.logistic_mixed(patterns), sim.logistic_mixed(dict(sorted(patterns.items(), reverse=True)))]
        for fit in fits:
            self.assertEqual(math.log(fit['sigma']), sim._LOG_SIGMA_BOUNDS[0])
            _, grad = sim._laplace(fit['beta'] + [sim._LOG_SIGMA_BOUNDS[0]], patterns)
            self.assertLess(max(abs(g) for g in grad[:4]), 1e-9)
            self.assertLess(grad[4], 0)
        for a, b in zip(fits[0]['beta'] + fits[0]['se'], fits[1]['beta'] + fits[1]['se']):
            self.assertAlmostEqual(a, b, delta=1e-8)

    def test_logistic_mixed_flat_in_sigma_is_a_failure(self):
        """40 items whose likelihood barely moves in log sigma from -5.5 to -8: no settled optimum, so no estimate,
        in every order (the estimates once depended on where the steps stopped)."""
        patterns = {0: 14, 2: 12, 9: 1, 4: 3, 1: 3, 6: 2, 5: 1, 10: 3, 7: 1}
        for order in (patterns, dict(sorted(patterns.items())), dict(sorted(patterns.items(), reverse=True))):
            self.assertIsNone(sim.logistic_mixed(order))

    def test_holm_is_applied_to_each_analysis(self):
        params = gate_b_params()
        draws = {'recall': [[1, 2, 2, 3]] * 30 + [[1, 1, 1, 1]] * 30, 'unnecessary': [[0, 1, 0, 0]] * 60}
        with mock.patch.object(sim.stats, 'holm_reject', wraps=sim.stats.holm_reject) as holm:
            sim.gate_b_analyse(draws, params)
        self.assertEqual(holm.call_count, len(sim.GATE_B_ANALYSES))
        for call in holm.call_args_list:
            self.assertEqual((len(call.args[0]), call.args[1]), (2, params['family_alpha']))

    def test_a_failed_mixed_fit_does_not_reject(self):
        params = gate_b_params()
        draws = {'recall': [[0, 0, 0, 0]] * 60, 'unnecessary': [[0, 0, 0, 0]] * 60}   # no call at all
        result = sim.gate_b_analyse(draws, params)
        self.assertTrue(result['fitFailed'])
        self.assertEqual(result['analyses']['logistic-mixed'], {'description': False, 'hook': False})

    def test_sign_flip_matches_brute_force(self):
        for values in ([1, 2, -1, 0, 2], [0, 0], [-2, -1, 1], [2, 2, 2, 1, -1, 0, 1]):
            observed = sum(values)
            hits = sum(1 for signs in itertools.product((1, -1), repeat=len(values))
                       if sum(s * v for s, v in zip(signs, values)) >= observed)
            self.assertAlmostEqual(sim.sign_flip_pvalue(values), hits / 2 ** len(values), places=15)

    def test_analyses_read_the_od17_outcomes_and_holm(self):
        params = gate_b_params()
        draws = {'recall': [[1, 2, 2, 3]] * 30 + [[1, 1, 1, 1]] * 30, 'unnecessary': [[0, 1, 0, 0]] * 60}
        result = sim.gate_b_analyse(draws, params)
        # Recall (majority call, cells in gate_b.CELLS order): current/absent fails, the others pass, so both
        # main effects are positive on 30 items and zero on the rest.
        self.assertTrue(all(result['analyses']['exact-mcnemar'].values()))
        # False positives: any call; current/present alone calls on every item, so the hook contrast is positive
        # on all 60 items and is not noninferior, while the description contrast is negative everywhere.
        self.assertEqual(result['fpNoninferior'], {'description': True, 'hook': False})
        # A Holm control: raw p-values that each pass alone but not under Holm.
        self.assertEqual(stats.holm_reject([0.03, 0.04], 0.05), [False, False])


class SimGateBTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        out = io.StringIO()
        with redirect_stdout(out):
            sim.main(gate_b_argv())
        cls.record = json.loads(out.getvalue())
        cls.result = cls.record['results']['gate-b']

    def test_type_i_and_ii(self):
        """SC-019: bound coverage at least nominal and each analysis' error rates reported per design option."""
        for bound in self.result['bounds']:
            if bound['classShare'] == 0:
                for key in ('recallLowerBound', 'falsePositiveUpperBound'):
                    self.assertFalse(bound[key]['coverage']['shownOutside'], (key, bound['recall']))
        for cell in self.result['scenarios']:
            for analysis in sim.GATE_B_ANALYSES:
                row = cell['analyses'][analysis]
                self.assertIn('familyWiseFalseRejection', row)
                if cell['scenario'] == 'null':
                    self.assertTrue(all('typeOneError' in row[n] for n in ('description', 'hook')))
                if cell['scenario'] == 'additive':
                    self.assertGreater(row['description']['rate'], 0.5)
        self.assertIn(self.result['summary']['pick'], sim.GATE_B_ANALYSES)

    def test_factorial_journal_replay(self):
        """REQ-018: the shipped factorial analysis replays every cell's journal identically and agrees with the
        simulated exact McNemar analysis."""
        summary = self.result['summary']['factorialReplay']
        self.assertEqual(summary['cells'], len(self.result['scenarios']))
        self.assertTrue(summary['allIdentical'])
        self.assertTrue(summary['allMatchSimulation'])
        for cell in self.result['scenarios']:
            self.assertEqual(cell['factorialReplay']['status'], 'complete')

    def test_met_at_the_boundary_is_a_type_one_error(self):
        boundary = [b for b in self.result['bounds'] if b['recall'] == 0.6 or b['falsePositive'] == 0.1]
        self.assertTrue(boundary)
        for b in boundary:
            self.assertIn('typeOneError', b['met'])
            if b['classShare'] == 0:
                self.assertFalse(b['met']['typeOneError']['shownOutside'])

    def test_summary_follows_the_cells(self):
        params = self.record['parameters']
        self.assertEqual(sim.gate_b_summary(self.result['scenarios'], self.result['bounds'], params),
                         self.result['summary'])

    def test_deterministic(self):
        out = io.StringIO()
        with redirect_stdout(out):
            sim.main(gate_b_argv(replicates=5, test_replicates=5, gate_b_scenario=['null'], class_share=[0.0]))
        first = json.loads(out.getvalue())['results']
        out = io.StringIO()
        with redirect_stdout(out):
            sim.main(gate_b_argv(replicates=5, test_replicates=5, gate_b_scenario=['null'], class_share=[0.0]))
        self.assertEqual(json.loads(out.getvalue())['results'], first)

    def test_required_options(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        empty = Path(tmp.name) / 'empty.json'
        empty.write_text('{}')
        for drop in ('recall_base', 'effect', 'fp_margin', 'eta', 'gate_b_alpha', 'family_alpha', 'recall_items',
                     'r_min', 'f_max', 'gate_b_scenario'):
            argv = gate_b_argv(**{drop: None}) + ['--params', str(empty)]
            with self.subTest(drop=drop), redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()), \
                    self.assertRaises(SystemExit):
                sim.main(argv)


def _summary_cell(scenario, *, share=0.0, items=156, replicates=600, rates):
    """A synthetic gate B cell carrying only what gate_b_summary reads; ``rates`` maps analysis -> (description,
    hook, family) rejection counts."""
    null = {'null': ('description', 'hook'), 'description': ('hook',), 'hook': ('description',)}.get(scenario, ())
    analyses = {}
    for analysis, counts in rates.items():
        row = {}
        for name, count in zip(('description', 'hook'), counts):
            row[name] = {'rate': count / replicates, 'interval': list(sim.mc_interval(count, replicates, 0.01))}
            if name in null:
                row[name]['typeOneError'] = {'rate': count / replicates}
        row['familyWiseFalseRejection'] = {'rate': counts[2] / replicates, 'nullEffects': list(null)}
        analyses[analysis] = row
    fp = {'description': {'rate': 0.0, 'interval': [0.0, 0.01], 'truePositiveContrastShare': 0.07},
          'hook': {'rate': 0.0, 'interval': [0.0, 0.01], 'truePositiveContrastShare': 0.07}}
    return {'scenario': scenario, 'rho': 0.41, 'correlation': 0.9, 'classShare': share, 'recallItems': items,
            'replicates': replicates, 'analyses': analyses, 'logisticMixedFailures': 0, 'falsePositiveNoninferior': fp,
            'falsePositiveRates': {c: 0.1 for c in sim.gate_b.CELLS},
            'tost': {'recall': {'rate': 0.5, 'trueInteraction': 0.0},
                     'falsePositive': {'rate': 0.5, 'trueInteraction': 0.0}},
            'factorialReplay': {'identical': True, 'matchesSimulation': True}}


class GateBSummaryTests(unittest.TestCase):
    PARAMS = {'recall_items': [156, 300], 'family_alpha': 0.05, 'mc_alpha': 0.01}
    ORDER = sim.GATE_B_ANALYSES   # exact-mcnemar, logistic-mixed, sign-flip

    def summary(self, cells):
        return sim.gate_b_summary(cells, [], self.PARAMS)

    def test_a_liberal_analysis_is_not_picked_for_its_power(self):
        """The Holm pattern of a liberal mixed model: per-effect rates near 0.03 in the double-null cells, family-wise
        0.06 in each, none alone shown above 0.05. Pooled over the 12 cells' family-wise checks it is, and the
        analysis is excluded although its power is the largest; the nominal ones are kept."""
        nulls = [_summary_cell('null', rates={'exact-mcnemar': (15, 15, 29), 'logistic-mixed': (19, 19, 36),
                                              'sign-flip': (15, 15, 28)}) for _ in range(12)]
        power = _summary_cell('additive', rates={'exact-mcnemar': (480, 480, 0), 'logistic-mixed': (560, 560, 0),
                                                 'sign-flip': (470, 470, 0)})
        out = self.summary(nulls + [power])
        mixed = out['analyses']['logistic-mixed']
        self.assertEqual((mixed['shownAboveLevel'], mixed['independentNullChecks']), ([], 12))
        self.assertFalse(mixed['pooledWithinLevel'])
        self.assertEqual(mixed['pooledFamilyWiseFalseRejection'][0], 0.06)
        self.assertTrue(out['analyses']['exact-mcnemar']['pooledWithinLevel'])
        self.assertEqual(out['pick'], 'exact-mcnemar')
        self.assertEqual(out['powerWithinSimulationError'], ['sign-flip'])

    def test_single_null_cells_count_once(self):
        """In a description or hook cell the family-wise check is the null effect's own check: one entry each."""
        out = self.summary([_summary_cell('description', rates={a: (400, 20, 20) for a in self.ORDER}),
                            _summary_cell('hook', rates={a: (20, 400, 20) for a in self.ORDER})])
        self.assertEqual(out['analyses']['sign-flip']['independentNullChecks'], 2)
        self.assertEqual(out['analyses']['sign-flip']['pooledFamilyWiseFalseRejection'][0], 40 / 1200)

    def test_one_high_check_is_judged_with_bonferroni(self):
        """A single family-wise check at 0.08 of 600 is above 0.05 at the uncorrected 0.01 but not after Bonferroni
        over the 13 cells; at 0.117 it is shown above the level either way and excludes the analysis."""
        rates = {'exact-mcnemar': (12, 12, 25), 'logistic-mixed': (12, 12, 25), 'sign-flip': (12, 12, 25)}
        nulls = [_summary_cell('null', rates=rates) for _ in range(12)]
        power = _summary_cell('additive', rates={a: (400, 400, 0) for a in self.ORDER})
        mild = _summary_cell('null', rates=dict(rates, **{'sign-flip': (30, 20, 48)}))
        self.assertTrue(sim.mc_interval(48, 600, 0.01)[0] > 0.05)
        out = self.summary(nulls + [mild, power])
        self.assertEqual(out['analyses']['sign-flip']['shownAboveLevel'], [])
        self.assertTrue(out['analyses']['sign-flip']['pooledWithinLevel'])
        strong = _summary_cell('null', rates=dict(rates, **{'sign-flip': (40, 30, 70)}))
        out = self.summary(nulls + [strong, power])
        self.assertEqual([w['nullEffects'] for w in out['analyses']['sign-flip']['shownAboveLevel']],
                         [['description', 'hook']])
        self.assertNotIn('sign-flip', [out['pick']] + out['powerWithinSimulationError'])

    def test_clustered_cells_and_other_sizes(self):
        """Clustered cells count in the worst type I error only; power is taken at the OD-7 size; ties go to the
        earlier analysis."""
        rates = {a: (20, 20, 35) for a in self.ORDER}
        cells = [_summary_cell('null', rates=rates),
                 _summary_cell('null', share=0.5, rates=dict(rates, **{'exact-mcnemar': (90, 20, 95)})),
                 _summary_cell('additive', rates={a: (400, 400, 0) for a in self.ORDER}),
                 _summary_cell('additive', items=300, rates=dict({a: (400, 400, 0) for a in self.ORDER},
                                                                 **{'sign-flip': (590, 590, 0)}))]
        out = self.summary(cells)
        self.assertEqual(out['analyses']['exact-mcnemar']['worstTypeOneError'], 95 / 600)   # the clustered family
        self.assertEqual(out['analyses']['exact-mcnemar']['independentNullChecks'], 1)
        self.assertEqual(out['pick'], 'exact-mcnemar')
        self.assertEqual(out['powerWithinSimulationError'], ['logistic-mixed', 'sign-flip'])
        self.assertEqual(out['analyses']['sign-flip']['minPower'], 400 / 600)
        self.assertEqual({a: out['analyses'][a]['shippedInLightningGateB'] for a in self.ORDER},
                         {'exact-mcnemar': True, 'logistic-mixed': False, 'sign-flip': False})


class SimGateBScenarioTests(unittest.TestCase):
    """Every scenario end to end at a weak cross-cell correlation, where the equal-rate false-positive share already
    exceeds the margin."""

    @classmethod
    def setUpClass(cls):
        out = io.StringIO()
        with redirect_stdout(out):
            sim.main(gate_b_argv(replicates=4, test_replicates=4, rho=[0.81], correlation=[0.5], class_share=[0.0],
                                 recall_items=[60], bound_recall=[0.6], bound_fp=[0.1],
                                 gate_b_scenario=list(sim.GATE_B_SCENARIOS)))
        cls.result = json.loads(out.getvalue())['results']['gate-b']
        cls.cells = {c['scenario']: c for c in cls.result['scenarios']}

    def test_each_scenario_assesses_its_nulls(self):
        self.assertEqual(set(self.cells), set(sim.GATE_B_SCENARIOS))
        nulls = {'null': {'description', 'hook'}, 'description': {'hook'}, 'hook': {'description'},
                 'additive': set(), 'interaction': set(), 'fp-boundary': {'description', 'hook'}}
        for scenario, cell in self.cells.items():
            for analysis in sim.GATE_B_ANALYSES:
                row = cell['analyses'][analysis]
                with self.subTest(scenario=scenario, analysis=analysis):
                    self.assertEqual({n for n in ('description', 'hook') if 'typeOneError' in row[n]},
                                     nulls[scenario])
        for metric in ('recall', 'falsePositive'):
            self.assertIn('typeOneError', self.cells['interaction']['tost'][metric])
            self.assertNotIn('typeOneError', self.cells['null']['tost'][metric])
        self.assertIn('typeOneError', self.cells['description']['falsePositiveNoninferior']['description'])

    def test_fp_boundary_sits_on_the_margin(self):
        """REQ-018 least favourable null: the description contrast is positive on exactly fp_margin of the items,
        reached by lowering the use-case-first cells when equal rates already exceed it."""
        null_share = self.cells['null']['falsePositiveNoninferior']['description']['truePositiveContrastShare']
        self.assertGreater(null_share, 0.1)
        cell = self.cells['fp-boundary']
        row = cell['falsePositiveNoninferior']['description']
        self.assertAlmostEqual(row['truePositiveContrastShare'], 0.1, delta=1e-6)
        self.assertIn('typeOneError', row)
        self.assertLess(cell['falsePositiveRates']['use-case-first/present'], 0.1)

    def test_zero_change_rows_cover_the_equal_rate_scenarios(self):
        rows = self.result['summary']['falsePositiveNoninferiorAtZeroChange']
        self.assertEqual({(r['scenario'], r['effect']) for r in rows},
                         {(s, e) for s in ('null', 'additive') for e in ('description', 'hook')}
                         | {('description', 'hook'), ('hook', 'description'), ('fp-boundary', 'hook')})
        for r in rows:
            if r['scenario'] in ('null', 'additive'):   # c = 0.5: the equal-rate share is above the margin
                self.assertEqual(r['kind'], 'typeOneError')


class GateBEvidenceTests(unittest.TestCase):
    PATH = Path(__file__).resolve().parents[1] / 'specs/091-invocation-gate/evidence/sim-gate-b.json'
    PARAMS = PATH.with_name('sim-gate-b-params.json')

    @classmethod
    def setUpClass(cls):
        cls.record = json.loads(cls.PATH.read_text())
        cls.result = cls.record['results']['gate-b']

    def test_committed_record_matches_its_parameters(self):
        params = json.loads(self.PARAMS.read_text())
        self.assertEqual((self.record['schema'], self.record['mode'], self.record['seed']),
                         (sim.SCHEMA, 'gate-b', params['seed']))
        self.assertRegex(self.record['code']['commit'], r'^[0-9a-f]{40}$')
        self.assertFalse(self.record['code']['dirty'])
        self.assertEqual(self.record['params']['path'], 'specs/091-invocation-gate/evidence/sim-gate-b-params.json')
        self.assertEqual(self.record['params']['sha256'], 'sha256:' + __import__('hashlib').sha256(
            self.PARAMS.read_bytes()).hexdigest())
        for key, value in params.items():
            if key != 'seed':
                self.assertEqual(self.record['parameters'][key], value, key)

    def test_committed_summary_follows_its_cells(self):
        assert_replays(self, sim.gate_b_summary(self.result['scenarios'], self.result['bounds'],
                                                self.record['parameters']), self.result['summary'], 'summary')

    def test_committed_cells_replay(self):
        params, seed = self.record['parameters'], self.record['seed']
        bound = next(b for b in self.result['bounds'] if b['classShare'] > 0)
        assert_replays(self, sim.gate_b_bounds_cell(seed=seed, rho=bound['rho'], class_share=bound['classShare'],
                                                    recall=bound['recall'], fp=bound['falsePositive'],
                                                    params=params, replicates=params['test_replicates']), bound)
        cell = next(c for c in self.result['scenarios'] if c['rho'] == 0.41 and c['scenario'] == 'null'
                    and c['recallItems'] == min(params['recall_items']) and c['classShare'] > 0)
        assert_replays(self, sim.gate_b_cell(seed=seed, rho=cell['rho'], correlation=cell['correlation'],
                                             class_share=cell['classShare'], scenario=cell['scenario'],
                                             recall_items=cell['recallItems'], params=params,
                                             replicates=params['replicates']), cell)


PILOT = sim.ROOT / 'specs/090-lightning-evaluation-v2/evidence/noise-pilot.json'


class PilotRerunTests(unittest.TestCase):
    """T019 (REQ-009, REQ-017): --all --pilot re-runs T004 to T006 with the gate A noise-pilot parameters."""

    def _pilot(self, edit) -> Path:
        report = json.loads(PILOT.read_text())
        edit(report)
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        path = Path(directory.name) / 'pilot.json'
        path.write_text(json.dumps(report))
        return path

    def test_the_committed_pilot_is_read(self):
        pilot = sim.load_pilot(PILOT)
        self.assertEqual(pilot['runId'], 'spec090-pilot-1')
        self.assertAlmostEqual(pilot['rho'], 0.6109215017064847)
        self.assertEqual(pilot['discordance'], 0.2)
        self.assertLess(pilot['rhoInterval'][0], pilot['rho'])
        self.assertTrue(pilot['sha256'].startswith('sha256:'))

    def test_a_pilot_that_cannot_size_is_refused(self):
        def sizing(report):
            return report['estimates']['sizingInput']
        edits = {
            'refused': lambda r: sizing(r).update(refused='pilot-incomplete'),
            'schema': lambda r: r.update(schema='other/v0'),
            'sizing schema': lambda r: sizing(r).update(schema='other/v0'),
            'incomplete': lambda r: r.update(complete=False),
            'no sizing input': lambda r: r['estimates'].pop('sizingInput'),
            'rho outside interval': lambda r: sizing(r).update(rho=0.95),
            'bound below estimate': lambda r: sizing(r).update(discordance_upper=0.1),
            'no cost ratio': lambda r: sizing(r).pop('cost_ratio'),
        }
        for name, edit in edits.items():
            with self.subTest(name), self.assertRaises(ValueError):
                sim.load_pilot(self._pilot(edit))

    def test_main_refuses_a_refused_pilot_before_any_simulation(self):
        path = self._pilot(lambda r: r['estimates']['sizingInput'].update(refused='pilot-drift'))
        with mock.patch.object(sim, 'MODES', dict(sim.MODES)) as modes, \
                redirect_stderr(io.StringIO()) as err, self.assertRaises(SystemExit):
            modes['gate-a'] = sim.Mode('x', (), lambda a: self.fail('ran a simulation'))
            sim.main(['--all', '--pilot', str(path), '--out', str(path.with_name('out.json'))])
        self.assertIn('refused', err.getvalue())
        self.assertFalse(path.with_name('out.json').exists())

    def test_a_target_above_the_discordance_bound_is_refused_before_any_simulation(self):
        path = self._pilot(lambda r: r['estimates']['sizingInput'].update(discordance=0.05, discordance_upper=0.1))
        modes = {k: (sim.Mode(m.help, m.required, lambda a: self.fail('ran a simulation'), m.default_params)
                     if k in sim.PILOT_MODES else m) for k, m in sim.MODES.items()}
        with mock.patch.object(sim, 'MODES', modes), redirect_stderr(io.StringIO()) as err, \
                self.assertRaises(SystemExit):
            sim.main(['--all', '--pilot', str(path), '--out', str(path.with_name('out.json'))])
        self.assertIn('exceeds the pilot discordance upper bound', err.getvalue())
        self.assertFalse(path.with_name('out.json').exists())

    def test_pilot_is_refused_outside_all(self):
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            sim.main(['--check', '--seed', '1', '--replicates', '2', '--prompts', '10', '--classes', '2',
                      '--pass-share', '0.8', '--pilot', str(PILOT)])

    def test_sizing_follows_the_plan_formula_and_the_cap(self):
        params = json.loads((sim.ROOT / sim.MODES['selection'].default_params).read_text())
        pilot = sim.load_pilot(PILOT)
        sizing = sim.pilot_sizing(pilot, params)
        delta, target = params['margin'], params['margin'] + params['target_gap']
        z = NormalDist().inv_cdf(1 - params['family_alpha'] / params['max_challengers']) + NormalDist().inv_cdf(0.8)
        for row in sizing['rows']:
            expected = math.ceil((z * math.sqrt(row['discordance'] - target ** 2) / (target - delta)) ** 2)
            self.assertEqual(row['confirmationPrompts'], expected)
            r_star = max(1, math.floor(math.sqrt(pilot['costRatio'] * (1 - row['rho']) / row['rho']) + 0.5))
            self.assertEqual(row['eliminationRepetitions'], r_star)
            rollouts = (params['max_challengers'] + 1) * expected * 3
            if rollouts > row['cap']:
                self.assertEqual(row['refused']['code'], 'cap-below-confirmation-slice')
            else:
                self.assertIsNone(row['refused'])
                self.assertEqual(row['eliminationBudget'], row['cap'] - rollouts)
                self.assertGreater(row['eliminationPrompts'], 0)
        point = [r for r in sizing['rows'] if r['discordanceBasis'] == 'point']
        self.assertEqual({r['confirmationPrompts'] for r in point}, {164})

    def test_all_runs_each_mode_on_its_committed_params_with_the_pilot_values(self):
        seen = {}

        def stub(name):
            def run(args):
                seen[name] = args
                if name == 'gate-a':
                    return {'scenarios': []}
                if name == 'all-fail':
                    return {'summary': {'od2Implication': {}}}
                return {}
            return run

        modes = {k: (sim.Mode(m.help, m.required, stub(k), m.default_params, m.default_out)
                     if k in sim.PILOT_MODES else m) for k, m in sim.MODES.items()}
        with tempfile.TemporaryDirectory() as directory, mock.patch.object(sim, 'MODES', modes):
            out = Path(directory) / 'record.json'
            self.assertEqual(sim.main(['--all', '--pilot', str(PILOT), '--out', str(out)]), 0)
            record = json.loads(out.read_text())['results']['all']
        pilot = sim.load_pilot(PILOT)
        rhos = [pilot['rho'], *pilot['rhoInterval']]
        self.assertEqual(record['pilot'], pilot)
        self.assertEqual(record['pilot']['sha256'], 'sha256:' + hashlib.sha256(PILOT.read_bytes()).hexdigest())
        for name in sim.PILOT_MODES:
            committed = json.loads((sim.ROOT / sim.MODES[name].default_params).read_text())
            args = seen[name]
            self.assertEqual(args.rho, rhos)
            self.assertEqual(args.seed, committed['seed'])
            self.assertEqual(args.replicates, committed['replicates'])
            self.assertEqual(record[name]['params']['sha256'],
                             'sha256:' + hashlib.sha256((sim.ROOT / sim.MODES[name].default_params).read_bytes())
                             .hexdigest())
        self.assertEqual(seen['selection'].cost_ratio, pilot['costRatio'])
        self.assertIsNone(seen['all-fail'].gate_a_record)
        self.assertEqual(record['all-fail']['result']['summary']['od2Implication']['gateA']['met'], [])
        self.assertEqual(record['sizing'], sim.pilot_sizing(pilot, vars(seen['selection'])))

if __name__ == '__main__':
    unittest.main()
