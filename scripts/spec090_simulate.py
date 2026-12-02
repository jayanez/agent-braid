# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-090 simulation harness for the Lightning gates (T003; REQ-017, REQ-033). No rollout is spent.

Pool model. A prompt's p (its per-repetition probability of a valid first attempt) is drawn in two stages: a class
mean m ~ Beta(kappa*mu, kappa*(1-mu)) shared by the prompts of one template class, then p | m ~ Beta(s*m, s*(1-m)).
Repetitions are independent given p. Three parameters fix a pool:

- ``mean`` mu = E[p];
- ``rho``, the within-prompt correlation of repetition outcomes, Var(p) / (mu(1-mu)) (what the ANOVA ICC of
  per-prompt pass counts estimates: 0.41 to 0.81 on v2 to v4, replaced by the pilot value in T019);
- ``class_share`` lambda in [0, 1), the share of Var(p) that is between classes: the between-class variance of the
  class mean is lambda*rho*mu(1-mu). lambda = 0 is the independent scenario (kappa infinite, m = mu); lambda > 0 is
  the template-clustered scenario of REQ-033, and a grid of lambda is a grid of between-class variances. rho is the
  same in both scenarios: rho is the marginal (population) correlation. The ANOVA ICC of one split with K realized
classes reads lower, because within one split the K class means are fixed draws (at 100 prompts, share 0.75 and
K = 7, a marginal 0.41 reads near 0.37 and 0.81 near 0.75). A pilot's measured ICC is such a within-split value;
mapping it to rho is the T019 caller's choice, and the check mode records both.

Then kappa = 1/(lambda*rho) - 1 and s = (1 - lambda*rho)/(rho(1 - lambda)) - 1. Pool quantities (passing share
E[3p^2 - 2p^3], all-fail rate E[(1-p)^3], the between-class correlation of prompt pass outcomes that the OD-15
fallback (b) uses) are exact, from Beta moments. Draws are seeded: each replicate has its own stream, keyed by
seed, scenario label and replicate index, so a replicate is reproducible alone and in any order. A record carries
the seed, the Python version (``random.betavariate`` is stable within a CPython release, not guaranteed across
releases) and a sha256 digest of every replicate's integer outcomes (counts and classes; the float p and class means
come from libm, whose last bits differ across platforms).

Owner-decision values (OD-1 alpha, OD-2 tau, OD-13 split size, OD-15 tolerance) are parameters with no default.

    python -m scripts.spec090_simulate --check --seed 1 --replicates 500 --prompts 100 --classes 7 --pass-share 0.8

Modes are registered in ``MODES``; T004 (``--gate-a``), T005 (``--all-fail``), T006 (``--selection``), T007
(``--replay``), SPEC-091 T007 (``--gate-b``) and T019 (``--all --pilot``) add entries and options without changing the pool or draws. Option
values may come from a JSON ``--params`` file (command-line options win), and a mode may name a committed default
parameters file, so a verification command such as ``--gate-a`` needs no other argument. A record nests each mode's
output under ``results[<mode>]``, so a combined run keeps every mode's output apart.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import platform
import random
import subprocess
import sys
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from statistics import NormalDist
from typing import Callable

from agent_braid import lightning_gate_b as gate_b
from agent_braid import lightning_selection as sel
from agent_braid import lightning_stats as stats

SCHEMA = 'spec090-simulation/v0.1'
OBSERVED_RHO = (0.41, 0.52, 0.81)   # within-prompt ANOVA ICC of v3, v2, v4 (SPEC-079 T008 diagnosis)
DEFAULT_CLASS_SHARES = (0.0, 0.25, 0.5, 0.75)
_BISECTION_STEPS = 200


# --- input checks -------------------------------------------------------------------------------------------------


def _real(name: str, value) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(f'{name} must be a finite number, got {value!r}')
    return float(value)


def _open_unit(name: str, value) -> float:
    value = _real(name, value)
    if not 0.0 < value < 1.0:
        raise ValueError(f'{name} must be in (0, 1), got {value!r}')
    return value


def _positive_int(name: str, value) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise ValueError(f'{name} must be a positive integer, got {value!r}')
    return value


# --- pool model ---------------------------------------------------------------------------------------------------


def _conditional_poly(k: int, s: float) -> list[float]:
    """Coefficients in m of E[p^k | m] = prod_{j<k} (s m + j) / (s + j) for p | m ~ Beta(s m, s (1 - m))."""
    coeffs = [1.0]
    for j in range(k):
        nxt = [0.0] * (len(coeffs) + 1)
        for i, c in enumerate(coeffs):
            nxt[i] += c * j / (s + j)
            nxt[i + 1] += c * s / (s + j)
        coeffs = nxt
    return coeffs


@dataclass(frozen=True)
class Pool:
    """A candidate pool with known p: class mean m, then p | m, both Beta (module docstring)."""

    mean: float
    rho: float
    class_share: float = 0.0

    def __post_init__(self):
        _open_unit('mean', self.mean)
        _open_unit('rho', self.rho)
        share = _real('class_share', self.class_share)
        if not 0.0 <= share < 1.0:
            raise ValueError(f'class_share must be in [0, 1), got {share!r}')

    @property
    def prompt_concentration(self) -> float:
        lam, rho = self.class_share, self.rho
        return (1 - lam * rho) / (rho * (1 - lam)) - 1

    @property
    def class_concentration(self) -> float:
        return math.inf if self.class_share == 0 else 1 / (self.class_share * self.rho) - 1

    @property
    def between_class_variance(self) -> float:
        return self.class_share * self.rho * self.mean * (1 - self.mean)

    def _class_moments(self, order: int) -> list[float]:
        """E[m^i] for i = 0..order."""
        if self.class_share == 0:
            return [self.mean ** i for i in range(order + 1)]
        kappa = self.class_concentration
        a, out, acc = kappa * self.mean, [1.0], 1.0
        for j in range(order):
            acc *= (a + j) / (kappa + j)
            out.append(acc)
        return out

    def moment(self, k: int) -> float:
        """E[p^k] over the pool."""
        poly = _conditional_poly(k, self.prompt_concentration)
        return math.fsum(c * m for c, m in zip(poly, self._class_moments(len(poly) - 1)))

    def _outcome_poly(self, outcome: str, repetitions: int) -> list[float]:
        """Coefficients in m of P(outcome | m) for one prompt run ``repetitions`` times.

        ``pass``: a strict majority of valid repetitions; ``all-fail``: none valid. P(c valid | m) is
        C(k, c) E[p^c (1 - p)^(k - c) | m], expanded through the conditional moments of p.
        """
        k = _positive_int('repetitions', repetitions)
        if outcome == 'pass':
            counts = [c for c in range(k + 1) if majority_pass(c, k)]
        elif outcome == 'all-fail':
            counts = [0]
        else:
            raise ValueError(f'outcome must be pass or all-fail, got {outcome!r}')
        s = self.prompt_concentration
        poly = [0.0] * (k + 1)
        for c in counts:
            for j in range(k - c + 1):
                weight = math.comb(k, c) * math.comb(k - c, j) * (-1) ** j
                for i, coeff in enumerate(_conditional_poly(c + j, s)):
                    poly[i] += weight * coeff
        return poly

    def outcome_rate(self, outcome: str, repetitions: int = 3) -> float:
        poly = self._outcome_poly(outcome, repetitions)
        return math.fsum(c * m for c, m in zip(poly, self._class_moments(len(poly) - 1)))

    def pass_share(self, repetitions: int = 3) -> float:
        """E[pi(p)]: the probability that a prompt passes by strict majority (3p^2 - 2p^3 at 3 repetitions)."""
        return self.outcome_rate('pass', repetitions)

    def all_fail_rate(self, repetitions: int = 3) -> float:
        """theta = E[(1 - p)^k]: the probability that no repetition of a prompt is valid (0/3 at k = 3)."""
        return self.outcome_rate('all-fail', repetitions)

    def within_prompt_icc(self) -> float:
        """Marginal Var(p) / (mu(1 - mu)). One split's ANOVA ICC reads lower under clustering (module docstring)."""
        mu = self.moment(1)
        return (self.moment(2) - mu * mu) / (mu * (1 - mu))

    def class_icc(self, outcome: str = 'pass', repetitions: int = 3) -> float:
        """Correlation of one outcome of two prompts of one class, Var(P(outcome | m)) / (P(1 - P)).

        The pass version is the rho_class of the OD-15 fallback (b) for the passing share; the all-fail version
        serves the all-fail bound.
        """
        g = self._outcome_poly(outcome, repetitions)
        if self.class_share == 0:
            return 0.0
        g2 = [0.0] * (2 * len(g) - 1)
        for i, a in enumerate(g):
            for j, b in enumerate(g):
                g2[i + j] += a * b
        moments = self._class_moments(len(g2) - 1)
        eg = math.fsum(c * m for c, m in zip(g, moments))
        eg2 = math.fsum(c * m for c, m in zip(g2, moments))
        return (eg2 - eg * eg) / (eg * (1 - eg))

    def class_pass_icc(self, repetitions: int = 3) -> float:
        return self.class_icc('pass', repetitions)


def _pool_for(target: float, rho: float, class_share: float, value: Callable[[Pool], float],
              increasing: bool) -> Pool:
    target = _open_unit('target', target)
    lo, hi = 0.0, 1.0
    for _ in range(_BISECTION_STEPS):
        mid = (lo + hi) / 2
        if mid in (lo, hi):
            break
        if (value(Pool(mid, rho, class_share)) < target) == increasing:
            lo = mid
        else:
            hi = mid
    return Pool((lo + hi) / 2, rho, class_share)


def pool_for_pass_share(target: float, *, rho: float, class_share: float = 0.0, repetitions: int = 3) -> Pool:
    """The pool with the given rho and class share whose passing share equals ``target`` (e.g. a gate boundary)."""
    _positive_int('repetitions', repetitions)
    return _pool_for(target, rho, class_share, lambda pool: pool.pass_share(repetitions), increasing=True)


def pool_for_all_fail_rate(target: float, *, rho: float, class_share: float = 0.0, repetitions: int = 3) -> Pool:
    """The pool with the given rho and class share whose all-fail rate theta equals ``target``."""
    _positive_int('repetitions', repetitions)
    return _pool_for(target, rho, class_share, lambda pool: pool.all_fail_rate(repetitions), increasing=False)


# --- seeded draws -------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Replicate:
    probabilities: tuple[float, ...]  # p per prompt
    counts: tuple[int, ...]        # valid repetitions per prompt
    class_of: tuple[int, ...]      # class index per prompt
    class_means: tuple[float, ...]  # latent class mean m per class
    defective: tuple[bool, ...] = ()  # prompts hit by a deterministic defect (always 0 valid), when simulated


def replicate_rng(seed: int, label: str, index: int) -> random.Random:
    """The stream of one replicate; independent of how many other replicates were drawn before it."""
    return random.Random(f'spec090/{seed}/{label}/{index}')


def _beta(rng: random.Random, concentration: float, m: float) -> float:
    if m <= 0.0:
        return 0.0
    if m >= 1.0:
        return 1.0
    return rng.betavariate(concentration * m, concentration * (1 - m))


def draw_probabilities(pool: Pool, prompts: int, classes: int, rng: random.Random
                       ) -> tuple[list[float], list[int], list[float]]:
    """p per prompt, class per prompt (round-robin, so sizes differ by at most one) and the class means."""
    prompts, classes = _positive_int('prompts', prompts), _positive_int('classes', classes)
    if classes > prompts:
        raise ValueError(f'classes ({classes}) must not exceed prompts ({prompts})')
    if pool.class_share == 0:
        means = [pool.mean] * classes
    else:
        means = [_beta(rng, pool.class_concentration, pool.mean) for _ in range(classes)]
    class_of = [i % classes for i in range(prompts)]
    s = pool.prompt_concentration
    return [_beta(rng, s, means[c]) for c in class_of], class_of, means


def draw_counts(probabilities: list[float], repetitions: int, rng: random.Random) -> list[int]:
    repetitions = _positive_int('repetitions', repetitions)
    return [sum(1 for _ in range(repetitions) if rng.random() < p) for p in probabilities]


def draw_replicate(pool: Pool, *, seed: int, label: str, index: int, prompts: int, classes: int,
                   repetitions: int = 3, defect_rate: float = 0.0) -> Replicate:
    """One seeded replicate of a split: ``prompts`` prompts in ``classes`` classes, ``repetitions`` each (3, R3).

    ``defect_rate`` d > 0 adds a deterministic defect: each prompt is independently hit with probability d (from
    its own stream, so the pool draws are unchanged) and a hit prompt has no valid repetition, whatever its p.
    """
    d = _real('defect_rate', defect_rate)
    if not 0.0 <= d < 1.0:
        raise ValueError(f'defect_rate must be in [0, 1), got {defect_rate!r}')
    rng = replicate_rng(seed, label, index)
    probabilities, class_of, means = draw_probabilities(pool, prompts, classes, rng)
    counts = draw_counts(probabilities, repetitions, rng)
    defective = [False] * prompts
    if d > 0:
        hits = random.Random(f'spec090/{seed}/{label}/{index}/defect')
        defective = [hits.random() < d for _ in range(prompts)]
        counts = [0 if bad else c for c, bad in zip(counts, defective)]
    return Replicate(tuple(probabilities), tuple(counts), tuple(class_of), tuple(means), tuple(defective))


def defect_theta(pool: Pool, defect_rate: float, repetitions: int = 3) -> float:
    """All-fail rate of a pool with a deterministic defect at rate d: d + (1 - d) theta."""
    return defect_rate + (1 - defect_rate) * pool.all_fail_rate(repetitions)


def draws_digest(replicates: list[Replicate]) -> str:
    """sha256 of the integer outcomes of every replicate: valid counts and class assignments, which are what every
    decision reads. The latent p and class means are left out because ``random.betavariate`` goes through libm
    (log, exp), whose last bits differ across platforms (macOS and Linux disagree), while the counts drawn from
    them agree."""
    payload = json.dumps([[r.counts, r.class_of] + ([r.defective] if any(r.defective) else []) for r in replicates],
                         separators=(',', ':'))
    return 'sha256:' + hashlib.sha256(payload.encode()).hexdigest()


# --- estimators ---------------------------------------------------------------------------------------------------


def majority_pass(count: int, repetitions: int) -> bool:
    """A prompt passes when a strict majority of its repetitions is valid (2 of 3)."""
    return 2 * count > repetitions


def anova_icc(counts: list[int], repetitions: int) -> float | None:
    """One-way ANOVA ICC from per-prompt valid counts; ``None`` when every repetition has the same outcome."""
    if isinstance(repetitions, bool) or not isinstance(repetitions, int) or repetitions < 2:
        raise ValueError(f'repetitions must be an integer of at least 2, got {repetitions!r}')
    if len(counts) < 2:
        raise ValueError('anova_icc needs at least two prompts')
    for c in counts:
        if isinstance(c, bool) or not isinstance(c, int) or not 0 <= c <= repetitions:
            raise ValueError(f'counts must be integers in [0, {repetitions}], got {c!r}')
    n, k = len(counts), repetitions
    grand = sum(counts) / (n * k)
    msb = k * math.fsum((c / k - grand) ** 2 for c in counts) / (n - 1)
    msw = math.fsum(c - c * c / k for c in counts) / (n * (k - 1))
    denominator = msb + (k - 1) * msw
    return None if denominator == 0 else (msb - msw) / denominator


def mc_interval(successes: int, trials: int, alpha: float) -> tuple[float, float]:
    """Exact two-sided 1 - alpha simulation interval for a rate over independent replicates."""
    return (stats.clopper_pearson_lower(successes, trials, alpha / 2),
            stats.clopper_pearson_upper(successes, trials, alpha / 2))


def _mean_interval(values: list[float], alpha: float) -> tuple[float, list[float]]:
    """Mean over independent replicates with a normal 1 - alpha interval (valid under clustering within one)."""
    r = len(values)
    if r < 2:
        raise ValueError('a simulation interval needs at least two replicates')
    mean = math.fsum(values) / r
    sd = math.sqrt(math.fsum((v - mean) ** 2 for v in values) / (r - 1))
    half = NormalDist().inv_cdf(1 - alpha / 2) * sd / math.sqrt(r)
    return mean, [mean - half, mean + half]


# --- modes --------------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Mode:
    """One simulation mode. ``required`` names the option destinations the mode refuses to run without;
    ``default_params`` is a committed parameters file (repository-relative) read when ``--params`` is not given,
    so that a later mode's verification command can run with no other arguments."""

    help: str
    required: tuple[str, ...]
    run: Callable[[argparse.Namespace], dict]
    default_params: str | None = None
    default_out: str | None = None   # repository-relative record path written when --out is not given


def _check(args: argparse.Namespace) -> dict:
    """Calibration check: exact pool quantities against seeded draws, per rho and class share."""
    if args.replicates < 2:
        raise ValueError('--check needs at least two replicates for its simulation intervals')
    k, scenarios = args.repetitions, []
    for rho in args.rho:
        for share in args.class_share:
            pool = pool_for_pass_share(args.pass_share, rho=rho, class_share=share, repetitions=k)
            label = f'check/rho={rho!r}/share={share!r}'
            reps = [draw_replicate(pool, seed=args.seed, label=label, index=i, prompts=args.prompts,
                                   classes=args.classes, repetitions=k)
                    for i in range(args.replicates)]
            passing = [sum(1 for c in r.counts if majority_pass(c, k)) / args.prompts for r in reps]
            zero = [sum(1 for c in r.counts if c == 0) / args.prompts for r in reps]
            iccs = [anova_icc(list(r.counts), k) for r in reps] if k > 1 and args.prompts > 1 else []
            defined = [x for x in iccs if x is not None]
            pass_mean, pass_ci = _mean_interval(passing, args.mc_alpha)
            zero_mean, zero_ci = _mean_interval(zero, args.mc_alpha)
            scenarios.append({
                'label': label,
                'exact': {'mean': pool.mean, 'rho': pool.rho, 'classShare': pool.class_share,
                          'betweenClassVariance': pool.between_class_variance, 'passShare': pool.pass_share(k),
                          'allFailRate': pool.all_fail_rate(k), 'withinPromptIcc': pool.within_prompt_icc(),
                          'classPassIcc': pool.class_icc('pass', k),
                          'classAllFailIcc': pool.class_icc('all-fail', k)},
                'simulated': {'passShare': pass_mean, 'passShareInterval': pass_ci, 'allFailRate': zero_mean,
                              'allFailInterval': zero_ci,
                              'meanAnovaIcc': math.fsum(defined) / len(defined) if defined else None,
                              'anovaIccUndefined': len(iccs) - len(defined)},
                'drawsDigest': draws_digest(reps),
            })
    return {'scenarios': scenarios}


# --- gate A (T004) -----------------------------------------------------------------------------------------------


def critical_passing(prompts: int, alpha: float, threshold: float) -> int | None:
    """Smallest passing count whose exact lower bound reaches ``threshold``; ``None`` when no count does."""
    for x in range(prompts + 1):
        if stats.clopper_pearson_lower(x, prompts, alpha) >= threshold:
            return x
    return None


def max_zero_prompts(prompts: int, alpha: float, tau: float) -> int:
    """Largest 0/3 count whose exact all-fail upper bound stays at or below ``tau``; -1 when none does."""
    best = -1
    for z in range(prompts + 1):
        if stats.all_fail_upper_bound(z, prompts, alpha) <= tau:
            best = z
        else:
            break
    return best


def exact_lower_bound_rejection(prompts: int, alpha: float, threshold: float, share: float) -> float:
    """P(lower bound >= threshold) when the passing count is Binomial(prompts, share): independent prompts."""
    x = critical_passing(prompts, alpha, threshold)
    return 0.0 if x is None else stats.binom_sf(x, prompts, share)


def class_rule(counts, class_of, repetitions: int) -> bool:
    """REQ-006: every class has at least half of its prompts passing."""
    passing: dict[int, int] = {}
    size: dict[int, int] = {}
    for c, k in zip(counts, class_of):
        size[k] = size.get(k, 0) + 1
        passing[k] = passing.get(k, 0) + majority_pass(c, repetitions)
    return all(2 * passing[k] >= size[k] for k in size)


def assess_rate(count: int, replicates: int, *, limit: float, upper: bool, mc_alpha: float) -> dict:
    """A simulated rate against a limit: the point estimate, its exact simulation interval, whether the point is
    within the limit, whether the interval excludes the limit (``shownOutside``) and whether it straddles it."""
    rate = count / replicates
    lo, hi = mc_interval(count, replicates, mc_alpha)
    within = rate <= limit if upper else rate >= limit
    shown_outside = lo > limit if upper else hi < limit
    return {'rate': rate, 'interval': [lo, hi], 'limit': limit, 'within': within, 'shownOutside': shown_outside,
            'borderline': lo <= limit <= hi}


def assess_independent(*, rejections: int | None, covered: int, replicates: int, alpha: float, mc_alpha: float,
                       exact: float | None = None) -> dict:
    """Independent prompts: type I error (boundary only, ``rejections`` given) at most alpha within simulation
    error and, when known, exactly; coverage at least 1 - alpha within simulation error."""
    out = {'coverage': assess_rate(covered, replicates, limit=1 - alpha, upper=False, mc_alpha=mc_alpha)}
    ok = not out['coverage']['shownOutside']
    if rejections is not None:
        out['typeOneError'] = assess_rate(rejections, replicates, limit=alpha, upper=True, mc_alpha=mc_alpha)
        ok = ok and not out['typeOneError']['shownOutside'] and (exact is None or exact <= alpha)
    out['ok'] = ok
    return out


def assess_clustered(*, rejections: int | None, covered: int, replicates: int, alpha: float, tolerance: float,
                     mc_alpha: float) -> dict:
    """OD-15: type I error (boundary only) at most alpha + tolerance and coverage at least 1 - alpha - tolerance,
    on point estimates with their simulation intervals recorded; otherwise the OD-15 fallback is required."""
    out = {'coverage': assess_rate(covered, replicates, limit=1 - alpha - tolerance, upper=False,
                                   mc_alpha=mc_alpha)}
    within = out['coverage']['within']
    if rejections is not None:
        out['typeOneError'] = assess_rate(rejections, replicates, limit=alpha + tolerance, upper=True,
                                          mc_alpha=mc_alpha)
        within = within and out['typeOneError']['within']
    out.update(withinTolerance=within, fallbackRequired=not within)
    return out


def gate_a_met(passing: int, zero: int, class_ok: bool, critical: int | None, max_zero: int) -> bool:
    """REQ-038 (a): met needs the lower bound, the all-fail bound and the class rule."""
    return critical is not None and passing >= critical and zero <= max_zero and class_ok


def _key(value: float) -> str:
    return repr(float(value))


def gate_a_cell(*, seed: int, rho: float, class_share: float, truth: str, target: float, params: dict,
                replicates: int) -> dict:
    """One scenario: a pool whose passing share is ``target`` (the boundary or an alternative), every OD-1 alpha
    and OD-2 tau evaluated on the same seeded replicates."""
    n, k, classes = params['prompts'], params['repetitions'], params['classes']
    pool = pool_for_pass_share(target, rho=rho, class_share=class_share, repetitions=k)
    label = f'gate-a/rho={rho!r}/share={class_share!r}/target={target!r}'
    reps = [draw_replicate(pool, seed=seed, label=label, index=i, prompts=n, classes=classes, repetitions=k)
            for i in range(replicates)]
    outcomes = [(sum(1 for c in r.counts if majority_pass(c, k)), sum(1 for c in r.counts if c == 0),
                 class_rule(r.counts, r.class_of, k)) for r in reps]
    class_ok = sum(1 for _, _, ok in outcomes if ok)
    true_share = pool.pass_share(k)
    by_alpha = {}
    for alpha in params['alpha']:
        lower = [stats.clopper_pearson_lower(x, n, alpha) for x in range(n + 1)]
        x_crit = critical_passing(n, alpha, params['threshold'])
        rejected = [x_crit is not None and x >= x_crit for x, _, _ in outcomes]   # REQ-002: bound at least 0.80
        rejections = sum(rejected)
        covered = sum(1 for x, _, _ in outcomes if lower[x] <= true_share)
        conj = {}
        for tau in params['tau']:
            z_max = max_zero_prompts(n, alpha, tau)
            met = sum(1 for x, z, ok in outcomes if gate_a_met(x, z, ok, x_crit, z_max))
            conj[_key(tau)] = {'maxZeroPrompts': z_max, 'met': met / replicates,
                               'metInterval': list(mc_interval(met, replicates, params['mc_alpha']))}
        row = {'criticalPassing': x_crit,
               'lowerBound': {'rejection': rejections / replicates,
                              'rejectionInterval': list(mc_interval(rejections, replicates, params['mc_alpha'])),
                              'coverage': covered / replicates,
                              'exactRejection': (exact_lower_bound_rejection(n, alpha, params['threshold'],
                                                                             true_share)
                                                 if class_share == 0 else None)},
               'conjunctive': conj}
        at_null = truth in ('boundary', 'conjunctive-null')
        row['assessment'] = (assess_independent(rejections=rejections if at_null else None, covered=covered,
                                                replicates=replicates, alpha=alpha, mc_alpha=params['mc_alpha'],
                                                exact=row['lowerBound']['exactRejection'] if at_null else None)
                             if class_share == 0 else
                             assess_clustered(rejections=rejections if at_null else None, covered=covered,
                                              replicates=replicates, alpha=alpha, tolerance=params['tolerance'],
                                              mc_alpha=params['mc_alpha']))
        if truth == 'conjunctive-null':
            # REQ-038 (a): a false met stays at or below alpha by the intersection-union principle.
            limit = alpha if class_share == 0 else alpha + params['tolerance']
            for tau_key, c in conj.items():
                met = round(c['met'] * replicates)
                c['assessment'] = assess_rate(met, replicates, limit=limit, upper=True, mc_alpha=params['mc_alpha'])
        by_alpha[_key(alpha)] = row
    return {'truth': truth, 'target': target, 'rho': rho, 'classShare': class_share,
            'pool': {'mean': pool.mean, 'passShare': true_share, 'allFailRate': pool.all_fail_rate(k),
                     'classPassIcc': pool.class_icc('pass', k)},
            'classRulePass': class_ok / replicates, 'byAlpha': by_alpha, 'drawsDigest': draws_digest(reps)}


def _gate_a(args: argparse.Namespace) -> dict:
    if any(a <= args.threshold for a in args.alternative):
        raise ValueError('every --alternative must exceed --threshold')
    if args.replicates < 2:
        raise ValueError('--gate-a needs at least two replicates')
    params = vars(args)
    truths = [('boundary', args.threshold)] + [('alternative', a) for a in sorted(args.alternative)]
    cells = [gate_a_cell(seed=args.seed, rho=rho, class_share=share, truth=truth, target=target, params=params,
                         replicates=args.replicates)
             for rho in args.rho for share in args.class_share for truth, target in truths]
    # The conjunctive verdict's worst case under the null: passing share at the boundary with a low all-fail rate
    # (small rho), so that the all-fail bound and the class rule nearly always hold.
    cells += [gate_a_cell(seed=args.seed, rho=rho, class_share=share, truth='conjunctive-null',
                          target=args.threshold, params=params, replicates=args.replicates)
              for rho in args.null_rho for share in args.class_share]
    independent_ok = {_key(a): all(c['byAlpha'][_key(a)]['assessment']['ok'] for c in cells
                                   if c['classShare'] == 0) for a in args.alpha}
    fallback = [{'alpha': a, 'truth': c['truth'], 'target': c['target'], 'rho': c['rho'],
                 'classShare': c['classShare'],
                 'typeOneError': row['assessment'].get('typeOneError', {}).get('rate'),
                 'coverage': row['assessment']['coverage']['rate']}
                for c in cells if c['classShare'] > 0
                for a, row in c['byAlpha'].items() if row['assessment']['fallbackRequired']]
    conjunctive = [{'alpha': a, 'tau': tau, 'rho': c['rho'], 'classShare': c['classShare'],
                    'falseMet': v['met'], 'within': v['assessment']['within']}
                   for c in cells if c['truth'] == 'conjunctive-null'
                   for a, row in c['byAlpha'].items() for tau, v in row['conjunctive'].items()]
    return {'scenarios': cells, 'summary': {'independentOk': independent_ok, 'fallbackRequired': fallback,
                                            'conjunctiveNull': conjunctive}}


# --- all-fail bound (T005) ----------------------------------------------------------------------------------------


def exact_all_fail_coverage(prompts: int, alpha: float, theta: float) -> float:
    """P(upper bound >= theta) when the 0/3 count is Binomial(prompts, theta): independent prompts."""
    below = [z for z in range(prompts + 1) if stats.all_fail_upper_bound(z, prompts, alpha) < theta]
    return 1.0 if not below else 1.0 - stats.binom_cdf(max(below), prompts, theta)


def exact_all_fail_pass(prompts: int, alpha: float, tau: float, theta: float) -> float:
    """P(upper bound <= tau): the probability that the all-fail condition holds, independent prompts."""
    z_max = max_zero_prompts(prompts, alpha, tau)
    return 0.0 if z_max < 0 else stats.binom_cdf(z_max, prompts, theta)


def all_fail_cell(*, seed: int, rho: float, class_share: float, kind: str, target: float, defect_rate: float,
                  params: dict, replicates: int) -> dict:
    """One scenario. ``theta``: a pool whose all-fail rate is ``target``; ``strong``: a pool whose passing share is
    ``target`` (the arms whose gate A met rate T004 found low); ``defect``: a strong pool of passing share
    ``target`` plus a deterministic defect at ``defect_rate``. Every OD-1 alpha and OD-2 tau on the same draws."""
    n, k, classes = params['prompts'], params['repetitions'], params['classes']
    if kind == 'theta':
        pool = pool_for_all_fail_rate(target, rho=rho, class_share=class_share, repetitions=k)
    elif kind in ('strong', 'defect'):
        pool = pool_for_pass_share(target, rho=rho, class_share=class_share, repetitions=k)
    else:
        raise ValueError(f'unknown all-fail scenario kind {kind!r}')
    theta = defect_theta(pool, defect_rate, k)
    # The null theta >= tau is read from the nominal target of a theta cell: bisection can land a few ulps below it,
    # and the cell at theta = tau is the boundary, where the false pass is largest.
    nominal = target if kind == 'theta' else theta
    label = f'all-fail/{kind}/rho={rho!r}/share={class_share!r}/target={target!r}/defect={defect_rate!r}'
    reps = [draw_replicate(pool, seed=seed, label=label, index=i, prompts=n, classes=classes, repetitions=k,
                           defect_rate=defect_rate) for i in range(replicates)]
    zeros = [sum(1 for c in r.counts if c == 0) for r in reps]
    independent = class_share == 0
    mc = params['mc_alpha']
    by_alpha = {}
    for alpha in params['alpha']:
        upper = [stats.all_fail_upper_bound(z, n, alpha) for z in range(n + 1)]
        covered = sum(1 for z in zeros if upper[z] >= theta)
        coverage = assess_rate(covered, replicates, limit=1 - alpha if independent else 1 - alpha - params['tolerance'],
                               upper=False, mc_alpha=mc)
        coverage['exact'] = exact_all_fail_coverage(n, alpha, theta) if independent else None
        ok = not coverage['shownOutside'] if independent else coverage['within']
        if independent:
            ok = ok and coverage['exact'] >= 1 - alpha
        by_tau = {}
        for tau in params['tau']:
            z_max = max_zero_prompts(n, alpha, tau)
            passed = sum(1 for z in zeros if z <= z_max)
            entry = {'maxZeroPrompts': z_max, 'nullTrue': nominal >= tau,
                     'pass': {'rate': passed / replicates, 'interval': list(mc_interval(passed, replicates, mc)),
                              'exact': exact_all_fail_pass(n, alpha, tau, theta) if independent else None}}
            if entry['nullTrue']:
                limit = alpha if independent else alpha + params['tolerance']
                entry['falsePass'] = assess_rate(passed, replicates, limit=limit, upper=True, mc_alpha=mc)
                good = (not entry['falsePass']['shownOutside'] and entry['pass']['exact'] <= alpha) if independent \
                    else entry['falsePass']['within']
                ok = ok and good
            if kind == 'defect':
                entry['detection'] = 1 - passed / replicates
            by_tau[_key(tau)] = entry
        by_alpha[_key(alpha)] = {'coverage': coverage, 'byTau': by_tau,
                                 'assessment': {'ok': ok} if independent else
                                 {'withinTolerance': ok, 'fallbackRequired': not ok}}
    return {'kind': kind, 'target': target, 'defectRate': defect_rate, 'rho': rho, 'classShare': class_share,
            'theta': theta, 'passShareWithDefect': (1 - defect_rate) * pool.pass_share(k),
            'pool': {'mean': pool.mean, 'passShare': pool.pass_share(k),
                                     'allFailRate': pool.all_fail_rate(k),
                                     'classAllFailIcc': pool.class_icc('all-fail', k)},
            'byAlpha': by_alpha, 'drawsDigest': draws_digest(reps)}


def _met_rows(gate_a: dict, strong: list[float]) -> list[dict]:
    """Gate A conjunctive met rates at the strong passing shares, from a ``--gate-a`` result."""
    return [{'alpha': a, 'tau': tau, 'rho': c['rho'], 'classShare': c['classShare'], 'passShare': c['target'],
             'met': v['met']}
            for c in gate_a['scenarios']
            if c['truth'] == 'alternative' and c['target'] in strong
            for a, row in c['byAlpha'].items() for tau, v in row['conjunctive'].items()]


def _gate_a_met_rates(path: Path, strong: list[float]) -> dict:
    """T004's conjunctive met rates at the strong passing shares, copied from its committed record."""
    data = path.read_bytes()
    record = json.loads(data)
    return {'path': _display_path(path), 'sha256': 'sha256:' + hashlib.sha256(data).hexdigest(),
            'met': _met_rows(record['results']['gate-a'], strong)}


def _all_fail(args: argparse.Namespace) -> dict:
    if args.replicates < 2:
        raise ValueError('--all-fail needs at least two replicates')
    if not set(args.defect_background) <= set(args.strong):
        raise ValueError('every --defect-background must also be a --strong share (its no-defect baseline)')
    params = vars(args)
    specs = ([('theta', theta, 0.0) for theta in sorted(args.theta)]
             + [('strong', s, 0.0) for s in sorted(args.strong)]
             + [('defect', b, d) for b in sorted(args.defect_background) for d in sorted(args.defect_rate)])
    cells = [all_fail_cell(seed=args.seed, rho=rho, class_share=share, kind=kind, target=target, defect_rate=d,
                           params=params, replicates=args.replicates)
             for rho in args.rho for share in args.class_share for kind, target, d in specs]
    independent_ok = {_key(a): all(c['byAlpha'][_key(a)]['assessment']['ok'] for c in cells if c['classShare'] == 0)
                      for a in args.alpha}
    fallback = [{'alpha': a, 'kind': c['kind'], 'target': c['target'], 'rho': c['rho'], 'classShare': c['classShare'],
                 'coverage': row['coverage']['rate']}
                for c in cells if c['classShare'] > 0
                for a, row in c['byAlpha'].items() if row['assessment']['fallbackRequired']]
    baseline = {(c['rho'], c['classShare'], c['target']): c for c in cells if c['kind'] == 'strong'}
    detection = []
    for c in cells:
        if c['kind'] != 'defect':
            continue
        base_cell = baseline[(c['rho'], c['classShare'], c['target'])]
        for a, row in c['byAlpha'].items():
            for tau, v in row['byTau'].items():
                base_pass = base_cell['byAlpha'][a]['byTau'][tau]['pass']['rate']
                detection.append({
                    'alpha': a, 'tau': tau, 'rho': c['rho'], 'classShare': c['classShare'], 'background': c['target'],
                    'defectRate': c['defectRate'], 'detection': v['detection'],
                    # The arm fails the tau condition on its own 0/3 prompts too; the share of the arm's passes the
                    # defect removes is the detection attributable to it.
                    'baselineFailure': 1 - base_pass,
                    'attributable': None if base_pass == 0 else (base_pass - v['pass']['rate']) / base_pass})
    strong = [{'alpha': a, 'tau': tau, 'rho': c['rho'], 'classShare': c['classShare'], 'passShare': c['target'],
               'theta': c['theta'], 'allFailPass': v['pass']['rate'], 'exact': v['pass']['exact']}
              for c in cells if c['kind'] == 'strong'
              for a, row in c['byAlpha'].items() for tau, v in row['byTau'].items()]
    implication = {'strongArms': strong,
                   'note': 'allFailPass is the probability that a strong arm meets the all-fail condition; it bounds '
                           'its gate A met rate, and T004 met rates (gateA) match it within simulation error.'}
    if args.gate_a_record is not None:
        implication['gateA'] = _gate_a_met_rates(args.gate_a_record, args.strong)
    return {'scenarios': cells, 'summary': {
        'independentOk': independent_ok, 'fallbackRequired': fallback, 'defectDetection': detection,
        'defectModel': 'each prompt is hit independently with probability defectRate and then has no valid '
                       'repetition; with a fixed count of 2 or 3 defective prompts detection is 1 at every alpha and '
                       'tau simulated, since maxZeroPrompts is at most 1',
        'od2Implication': implication}}


# --- selection (T006) ---------------------------------------------------------------------------------------------
#
# Candidate model. Pairing needs a joint model of every candidate's p on one prompt, which the Beta pool above does
# not give, so selection uses a probit-normal pool: prompt i has a latent difficulty z_i ~ N(0, 1) shared by every
# candidate, candidate j adds its own e_ij ~ N(0, 1), and p_ij = Phi(mu_j + s (sqrt(c) z_i + sqrt(1 - c) e_ij)).
# ``c`` is the cross-candidate latent correlation; ``s`` is calibrated so that the incumbent's within-prompt
# correlation Var(p) / (m (1 - m)) equals rho; mu_j is calibrated so that candidate j's majority-pass share is the
# incumbent's plus its advantage. Exact quantities come from Simpson integration over the normal density.

_SIMPSON_STEPS = 800
_SIMPSON_HALF_WIDTH = 8.0
SCENARIOS = ('null', 'margin', 'target', 'spread')
_SHARE_TOLERANCE = 1e-9   # exact shares come from bisection; ties between equal-share candidates are exact up to this


def _simpson_nodes() -> tuple[tuple[float, ...], tuple[float, ...]]:
    h = 2 * _SIMPSON_HALF_WIDTH / _SIMPSON_STEPS
    nodes = tuple(-_SIMPSON_HALF_WIDTH + i * h for i in range(_SIMPSON_STEPS + 1))
    density = NormalDist()
    weights = tuple((1 if i in (0, _SIMPSON_STEPS) else 4 if i % 2 else 2) * h / 3 * density.pdf(z)
                    for i, z in enumerate(nodes))
    return nodes, weights


_NODES, _WEIGHTS = _simpson_nodes()
_PHI = NormalDist()


def _normal_mean(f: Callable[[float], float]) -> float:
    """E[f(Z)], Z ~ N(0, 1)."""
    return math.fsum(w * f(z) for w, z in zip(_WEIGHTS, _NODES))


def _majority(p: float) -> float:
    """P(at least 2 of 3 valid) for one prompt of probability p."""
    return 3 * p * p - 2 * p ** 3


def _bisect_increasing(f: Callable[[float], float], target: float, lo: float, hi: float) -> float:
    for _ in range(_BISECTION_STEPS):
        mid = (lo + hi) / 2
        if mid in (lo, hi):
            break
        if f(mid) < target:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


@dataclass(frozen=True)
class CandidateModel:
    """The probit-normal pool of one selection scenario: location per candidate (index 0 the incumbent)."""

    scale: float
    correlation: float
    locations: tuple[float, ...]

    def p(self, j: int, z: float, e: float) -> float:
        c = self.correlation
        return _PHI.cdf(self.locations[j] + self.scale * (math.sqrt(c) * z + math.sqrt(1 - c) * e))

    def pass_share(self, j: int) -> float:
        return _normal_mean(lambda z: _majority(_PHI.cdf(self.locations[j] + self.scale * z)))

    def within_prompt_correlation(self, j: int) -> float:
        mean = _normal_mean(lambda z: _PHI.cdf(self.locations[j] + self.scale * z))
        second = _normal_mean(lambda z: _PHI.cdf(self.locations[j] + self.scale * z) ** 2)
        return (second - mean * mean) / (mean * (1 - mean))

    def discordance(self, a: int, b: int) -> float:
        """P(majority-pass outcomes of candidates a and b differ on one prompt): independent given z."""
        return _discordance(self.scale, self.correlation, self.locations[a], self.locations[b])


@lru_cache(maxsize=None)
def _discordance(scale: float, correlation: float, first: float, second: float) -> float:
    shared, own = math.sqrt(correlation) * scale, math.sqrt(1 - correlation) * scale

    def given(location, z):
        return _normal_mean(lambda e: _majority(_PHI.cdf(location + shared * z + own * e)))
    return _normal_mean(lambda z: (lambda x, y: x * (1 - y) + y * (1 - x))(given(first, z), given(second, z)))


@lru_cache(maxsize=None)
def _location_for_share(share: float, scale: float) -> float:
    return _bisect_increasing(lambda mu: _normal_mean(lambda z: _majority(_PHI.cdf(mu + scale * z))), share, -40, 40)


@lru_cache(maxsize=None)
def calibrate_scale(rho: float, share: float) -> float:
    """The scale s at which a candidate of majority-pass ``share`` has within-prompt correlation ``rho``."""
    def correlation(scale):
        return CandidateModel(scale, 0.5, (_location_for_share(share, scale),)).within_prompt_correlation(0)
    return _bisect_increasing(correlation, rho, 0.0, 50.0)


def scenario_advantages(scenario: str, challengers: int, margin: float, target: float) -> list[float]:
    """Each challenger's true majority-pass advantage over the incumbent. ``null``: none better; ``margin``: one at the
    margin (the least favourable null); ``target``: one at Delta; ``spread``: evenly from -Delta to Delta."""
    if scenario == 'null':
        return [0.0] * challengers
    if scenario == 'margin':
        return [margin] + [0.0] * (challengers - 1)
    if scenario == 'target':
        return [target] + [0.0] * (challengers - 1)
    if scenario == 'spread':
        if challengers == 1:
            return [target]
        return [-target + 2 * target * j / (challengers - 1) for j in range(challengers)]
    raise ValueError(f'unknown selection scenario {scenario!r}')


def candidate_model(*, rho: float, correlation: float, incumbent_share: float, advantages: list[float]
                    ) -> CandidateModel:
    scale = calibrate_scale(rho, incumbent_share)
    shares = [incumbent_share] + [incumbent_share + a for a in advantages]
    if not all(0.0 < s < 1.0 for s in shares):
        raise ValueError(f'candidate shares must lie in (0, 1), got {shares}')
    cache: dict[float, float] = {}
    locations = tuple(cache.setdefault(s, _location_for_share(s, scale)) for s in shares)
    return CandidateModel(scale, correlation, locations)


class SelectionDraws:
    """The seeded outcomes of one replicate, drawn lazily in a fixed order so that every rule and test reads the same
    data (common random numbers): elimination prompts in slice order, each with every candidate at ``repetitions``;
    the confirmation slice with every candidate at 3; the baseline's independent prompts; the challenger order."""

    def __init__(self, model: CandidateModel, *, seed: int, label: str, index: int, repetitions: int,
                 confirmation: int, baseline_prompts: int):
        k = len(model.locations)
        self.model, self.repetitions = model, repetitions
        self._elimination_rng = random.Random(f'spec090/{seed}/{label}/{index}/elimination')
        self.elimination: list[list[int]] = []
        self.confirmation = self._prompts(random.Random(f'spec090/{seed}/{label}/{index}/confirmation'),
                                          confirmation, 3)
        baseline = random.Random(f'spec090/{seed}/{label}/{index}/baseline')
        # n independent means: every candidate draws its own prompts, so its z_i are its own (not shared).
        self.baseline = [[self._prompts(baseline, 1, 1, only=j)[0][j] for _ in range(baseline_prompts)]
                         for j in range(k)]
        order = random.Random(f'spec090/{seed}/{label}/{index}/order')
        self.order = list(range(1, k))
        order.shuffle(self.order)            # challenger name i (c<i>) is candidate self.order[i]
        self.tie_break = order.random()

    def _prompts(self, rng: random.Random, count: int, repetitions: int, *, only: int | None = None
                 ) -> list[list[int]]:
        model, out = self.model, []
        candidates = range(len(model.locations)) if only is None else [only]
        for _ in range(count):
            z = rng.normalvariate(0.0, 1.0)
            row = [0] * len(model.locations)
            for j in candidates:
                p = model.p(j, z, rng.normalvariate(0.0, 1.0))
                row[j] = sum(1 for _ in range(repetitions) if rng.random() < p)
            out.append(row)
        return out

    def elimination_counts(self, upto: int) -> list[list[int]]:
        missing = upto - len(self.elimination)
        if missing > 0:
            self.elimination += self._prompts(self._elimination_rng, missing, self.repetitions)
        return self.elimination

    def outcomes(self) -> list:
        return [self.elimination, self.confirmation, self.baseline, self.order]


def _bools(count: int, repetitions: int) -> list[bool]:
    return [True] * count + [False] * (repetitions - count)


def _evaluator(draws: SelectionDraws, names: dict[str, int]):
    """An ``evaluate`` over the seeded draws: arm name -> candidate index, item ids e<i> and c<i>."""
    def evaluate(arms, items, repetitions):
        kinds = {i.id[0] for i in items}
        if kinds == {'e'}:
            rows = draws.elimination_counts(max(int(i.id[1:]) for i in items) + 1)
        elif kinds == {'c'}:
            rows = draws.confirmation
        else:
            raise ValueError(f'mixed or unknown items {sorted(kinds)}')
        return {arm: {i.id: _bools(rows[int(i.id[1:])][names[arm]], repetitions) for i in items} for arm in arms}
    return evaluate


def _items(prefix: str, count: int) -> list:
    return [sel.Item(f'{prefix}{i}', f'{prefix} prompt {i}', f'fp-{prefix}{i}') for i in range(count)]


def _selection_options(params: dict) -> list[tuple[str, str, float | None]]:
    """(rule, test, gamma) per option: every OD-11 rule with every test applicable at the margin."""
    tests = [('a', g) for g in params['gamma']] + [('b', None)] + ([('c', None)] if params['margin'] == 0 else [])
    return [(rule, test, gamma) for rule in ('halving', 'sysr', 'racing') for test, gamma in tests]


def _test_key(test: str, gamma: float | None) -> str:
    return test + ('' if gamma is None else f'/gamma={gamma!r}')


def _option_key(rule: str, test: str, gamma: float | None) -> str:
    return f'{rule}/{_test_key(test, gamma)}'


def _baseline_pick(draws: SelectionDraws, prompts: int) -> int:
    """Top-1 of n independent means over the incumbent and every challenger; ties by the replicate's own draw."""
    sums = [sum(row) for row in draws.baseline]
    best = max(sums)
    tied = [j for j, s in enumerate(sums) if s == best]
    return tied[min(len(tied) - 1, int(draws.tie_break * len(tied)))]


def _sizing_discordance(params: dict, oracle: float) -> float:
    """The discordance the confirmation slice is sized from: the scenario's true one (an oracle pilot), or the
    ``--sizing-discordance`` value, so a re-run sizes as a real run would from a pilot estimate (2026-12-02)."""
    value = params.get('sizing_discordance')
    return oracle if value is None else value


@dataclass(frozen=True)
class SelectionSetup:
    """One scenario's candidate model, confirmation sizing and OD-11 configurations: ``arguments`` holds each
    option's ``configure`` arguments (what a decision journal records), ``configs`` the configured options and
    ``refused`` the options whose configuration was refused, by option key."""

    model: CandidateModel
    advantages: list[float]
    discordance: float
    confirmation_prompts: int
    repetitions: int
    arguments: dict
    configs: dict
    refused: dict


def selection_setup(*, rho: float, correlation: float, scenario: str, cap: int, params: dict) -> SelectionSetup:
    """The candidate model of one scenario and every OD-11 option configured on it. Confirmation is sized from the
    true discordance between the Delta challenger and the incumbent (an oracle pilot); an option refused only for a
    too-small elimination slice is configured again on the slice size the refusal names."""
    k = params['challengers']
    margin, target = params['margin'], params['margin'] + params['target_gap']
    advantages = scenario_advantages(scenario, k, margin, target)
    model = candidate_model(rho=rho, correlation=correlation, incumbent_share=params['incumbent_share'],
                            advantages=advantages)
    sizing_model = candidate_model(rho=rho, correlation=correlation, incumbent_share=params['incumbent_share'],
                                   advantages=[target])
    q = _sizing_discordance(params, sizing_model.discordance(1, 0))
    n_conf = stats.confirmation_size(discordance=q, discordance_upper=q, family_alpha=params['family_alpha'],
                                     power=params['power'], margin=margin, target=target,
                                     max_challengers=params['max_challengers'])
    confirmation = _items('c', n_conf)
    arguments, configs, refused = {}, {}, {}
    for rule, test, gamma in _selection_options(params):
        key = _option_key(rule, test, gamma)
        common = dict(rule=rule, test=test, challengers=k, confirmation_items=confirmation,
                      confirmation_sha256=sel.slice_digest(confirmation), power=params['power'], margin=margin,
                      target=target, discordance=q, discordance_upper=q, family_alpha=params['family_alpha'],
                      max_candidates=params['max_candidates'], max_challengers=params['max_challengers'],
                      cost_ratio=params['cost_ratio'], rho=rho, cap=cap, gamma=gamma,
                      race_alpha=params['race_alpha'] if rule == 'racing' else None,
                      race_batch=params['race_batch'] if rule == 'racing' else None)
        try:
            arguments[key] = dict(common, elimination_items=_items('e', 1))
            configs[key] = sel.configure(**arguments[key])
        except stats.SizingError as error:
            if error.code != 'elimination-slice-too-small':
                del arguments[key]
                refused[key] = {'code': error.code, 'needed': error.needed}
                continue
            arguments[key] = dict(common, elimination_items=_items('e', error.needed))
            configs[key] = sel.configure(**arguments[key])
    return SelectionSetup(model, advantages, q, n_conf,
                          stats.elimination_repetitions(cost_ratio=params['cost_ratio'], rho=rho),
                          arguments, configs, refused)


def selection_cell(*, seed: int, rho: float, correlation: float, scenario: str, cap: int, params: dict,
                   replicates: int) -> dict:
    """One end-to-end scenario: every OD-11 rule and test on the same seeded replicates, against top-1 of n = 5
    independent means. Confirmation is sized from the true discordance between the Delta challenger and the
    incumbent (an oracle pilot), so that the comparison isolates selection from pilot error (T019 re-runs it)."""
    k, margin = params['challengers'], params['margin']
    setup = selection_setup(rho=rho, correlation=correlation, scenario=scenario, cap=cap, params=params)
    model, configs, n_conf = setup.model, setup.configs, setup.confirmation_prompts
    shares = [model.pass_share(j) for j in range(k + 1)]
    best = max(shares)
    label = f'selection/rho={rho!r}/c={correlation!r}/{scenario}/cap={cap!r}'
    cell = {'scenario': scenario, 'rho': rho, 'correlation': correlation, 'cap': cap,
            'advantages': setup.advantages, 'passShares': shares,
            'withinPromptCorrelation': [model.within_prompt_correlation(j) for j in range(k + 1)],
            'sizing': {'discordance': setup.discordance, 'confirmationPrompts': n_conf,
                       'repetitions': setup.repetitions},
            'refused': setup.refused}
    if not configs:
        cell['options'], cell['drawsDigest'] = {}, None
        return cell
    reps_used = setup.repetitions
    tallies = {key: {'epsilonGood': 0, 'replaced': 0, 'falseReplacement': 0, 'rollouts': 0, 'finalists': 0,
                     'bestFinalist': 0} for key in configs}
    baseline_good, digest = 0, hashlib.sha256()
    eps = params['epsilon']
    for index in range(replicates):
        draws = SelectionDraws(model, seed=seed, label=label, index=index, repetitions=reps_used,
                               confirmation=n_conf, baseline_prompts=params['baseline_prompts'])
        names = {'incumbent': 0, **{f'c{i}': j for i, j in enumerate(draws.order)}}
        challengers = [f'c{i}' for i in range(k)]
        evaluate = _evaluator(draws, names)
        eliminated = {}
        for key, config in configs.items():
            rule_key = config.rule
            if rule_key not in eliminated:
                eliminated[rule_key] = sel.eliminate(config, 'incumbent', challengers, evaluate)
            elimination = eliminated[rule_key]
            confirmation_result = sel.confirm(config, 'incumbent', elimination['finalists'], evaluate)
            picked = names[confirmation_result['winner']] if confirmation_result['winner'] else 0
            t = tallies[key]
            t['epsilonGood'] += shares[picked] >= best - eps - _SHARE_TOLERANCE
            t['replaced'] += picked != 0
            t['falseReplacement'] += picked != 0 and shares[picked] - shares[0] <= margin + _SHARE_TOLERANCE
            t['rollouts'] += elimination['rollouts'] + confirmation_result['rollouts']
            t['finalists'] += len(elimination['finalists'])
            t['bestFinalist'] += any(shares[names[f]] >= best - _SHARE_TOLERANCE for f in elimination['finalists'])
        pick = _baseline_pick(draws, params['baseline_prompts'])
        baseline_good += shares[pick] >= best - eps - _SHARE_TOLERANCE
        digest.update(json.dumps(draws.outcomes(), separators=(',', ':')).encode() + b'\n')
    mc = params['mc_alpha']

    def rate(count):
        return {'rate': count / replicates, 'interval': list(mc_interval(count, replicates, mc))}
    cell['baseline'] = {'epsilonGood': rate(baseline_good),
                        'rollouts': (k + 1) * params['baseline_prompts']}
    cell['options'] = {key: {'epsilonGood': rate(t['epsilonGood']), 'replaced': rate(t['replaced']),
                             'falseReplacement': rate(t['falseReplacement']),
                             'bestInFinalists': rate(t['bestFinalist']),
                             'meanFinalists': t['finalists'] / replicates, 'meanRollouts': t['rollouts'] / replicates,
                             'confirmationRolloutsReserved': configs[key].confirmation_rollouts,
                             'eliminationBudget': configs[key].elimination_budget}
                       for key, t in tallies.items()}
    cell['drawsDigest'] = 'sha256:' + digest.hexdigest()
    return cell


def confirmation_test_cell(*, seed: int, rho: float, correlation: float, margin: float, truth: str, params: dict,
                           replicates: int) -> dict:
    """One OD-11 test comparison: incumbent and one challenger whose true advantage is the margin (``boundary``, the
    size) or Delta (``alternative``, the power), on a confirmation slice sized by the plan.md formula. Each test is
    applied at the Holm worst-case level alpha / max_challengers and at alpha (a single finalist)."""
    target = margin + params['target_gap']
    advantage = margin if truth == 'boundary' else target
    model = candidate_model(rho=rho, correlation=correlation, incumbent_share=params['incumbent_share'],
                            advantages=[advantage])
    sizing_model = model if truth == 'alternative' else candidate_model(
        rho=rho, correlation=correlation, incumbent_share=params['incumbent_share'], advantages=[target])
    q = _sizing_discordance(params, sizing_model.discordance(1, 0))
    n = stats.confirmation_size(discordance=q, discordance_upper=q, family_alpha=params['family_alpha'],
                                max_challengers=params['max_challengers'], power=params['power'], margin=margin,
                                target=target)
    levels = {'holmWorstCase': params['family_alpha'] / params['max_challengers'], 'single': params['family_alpha']}
    tests = [('a', g) for g in params['gamma']] + [('b', None)] + ([('c', None)] if margin == 0 else [])
    label = f'confirmation/rho={rho!r}/c={correlation!r}/margin={margin!r}/{truth}'
    pairs = []
    for index in range(replicates):
        rng = random.Random(f'spec090/{seed}/{label}/{index}')
        wins = losses = 0
        for _ in range(n):
            z = rng.normalvariate(0.0, 1.0)
            passed = []
            for j in (0, 1):
                p = model.p(j, z, rng.normalvariate(0.0, 1.0))
                passed.append(2 * sum(1 for _ in range(3) if rng.random() < p) > 3)
            wins += passed[1] and not passed[0]
            losses += passed[0] and not passed[1]
        pairs.append((wins, losses))
    mc = params['mc_alpha']
    by_test = {}
    for test, gamma in tests:
        pvalues = [sel.confirmation_pvalue(test, wins=w, losses=l, prompts=n, margin=margin, gamma=gamma)
                   for w, l in pairs]
        row = {}
        for name, level in levels.items():
            count = sum(1 for p in pvalues if p <= level)
            entry = {'level': level, 'rate': count / replicates, 'interval': list(mc_interval(count, replicates, mc))}
            if truth == 'boundary':
                entry['assessment'] = assess_rate(count, replicates, limit=level, upper=True, mc_alpha=mc)
            row[name] = entry
        by_test[_test_key(test, gamma)] = row
    return {'truth': truth, 'margin': margin, 'target': target, 'advantage': advantage, 'rho': rho,
            'correlation': correlation, 'discordance': model.discordance(1, 0), 'sizingDiscordance': q, 'prompts': n,
            'plannedPower': params['power'], 'byTest': by_test,
            'drawsDigest': 'sha256:' + hashlib.sha256(json.dumps(pairs, separators=(',', ':')).encode()).hexdigest()}


def _selection(args: argparse.Namespace) -> dict:
    if args.replicates < 2 or args.test_replicates < 2:
        raise ValueError('--selection needs at least two replicates')
    if args.challengers > args.max_candidates:
        raise ValueError('--challengers must not exceed --max-candidates (OD-7)')
    params = vars(args)
    tests = [confirmation_test_cell(seed=args.seed, rho=rho, correlation=c, margin=m, truth=truth, params=params,
                                    replicates=args.test_replicates)
             for rho in args.rho for c in args.correlation for m in args.test_margin
             for truth in ('boundary', 'alternative')]
    cells = [selection_cell(seed=args.seed, rho=rho, correlation=c, scenario=s, cap=cap, params=params,
                            replicates=args.replicates)
             for rho in args.rho for c in args.correlation for s in args.scenario for cap in args.cap]
    return {'confirmationTests': tests, 'scenarios': cells, 'summary': selection_summary(tests, cells)}


def selection_summary(tests: list[dict], cells: list[dict]) -> dict:
    """Per OD-11 option: the H1 comparison with n = 5 independent means, the family-wise false replacement, and the
    test sizes and powers, all as recorded rates with their simulation intervals (no verdict: T018 records H1)."""
    h1, fwer, refusals = [], [], []
    for cell in cells:
        for key, refusal in sorted(cell['refused'].items()):
            refusals.append({'rho': cell['rho'], 'correlation': cell['correlation'], 'scenario': cell['scenario'],
                             'cap': cell['cap'], 'option': key, **refusal})
        base = cell.get('baseline')
        for key, option in sorted(cell['options'].items()):
            where = {'rho': cell['rho'], 'correlation': cell['correlation'], 'scenario': cell['scenario'],
                     'cap': cell['cap'], 'option': key}
            if cell['scenario'] in ('target', 'spread'):
                paired, n5 = option['epsilonGood'], base['epsilonGood']
                h1.append({**where, 'paired': paired['rate'], 'pairedInterval': paired['interval'],
                           'n5': n5['rate'], 'n5Interval': n5['interval'],
                           'pairedMeanRollouts': option['meanRollouts'], 'n5Rollouts': base['rollouts'],
                           'atLeastN5': paired['rate'] >= n5['rate'],
                           'shownBelowN5': paired['interval'][1] < n5['interval'][0]})
            if cell['scenario'] in ('null', 'margin'):
                fwer.append({**where, 'falseReplacement': option['falseReplacement']['rate'],
                             'interval': option['falseReplacement']['interval']})
    # Both levels: halving and SySRs leave one finalist, so Holm tests it at alpha, not alpha / max_challengers.
    sizes = [{'rho': t['rho'], 'correlation': t['correlation'], 'margin': t['margin'], 'prompts': t['prompts'],
              'test': name, 'levelName': level, 'level': row[level]['level'], 'size': row[level]['rate'],
              'aboveLevel': row[level]['rate'] > row[level]['level'],
              'shownAboveLevel': row[level]['assessment']['shownOutside']}
             for t in tests if t['truth'] == 'boundary' for name, row in sorted(t['byTest'].items())
             for level in sorted(row)]
    powers = [{'rho': t['rho'], 'correlation': t['correlation'], 'margin': t['margin'], 'prompts': t['prompts'],
               'test': name, 'levelName': level, 'level': row[level]['level'], 'power': row[level]['rate'],
               'planned': t['plannedPower']}
              for t in tests if t['truth'] == 'alternative' for name, row in sorted(t['byTest'].items())
              for level in sorted(row)]
    return {'h1': h1, 'familyWiseFalseReplacement': fwer, 'testSize': sizes, 'testPower': powers,
            'refused': refusals}


# --- decision journal replay (T007; REQ-016) ----------------------------------------------------------------------
#
# Each replicate draws candidate outcomes from the T006 candidate model (its own seed and labels) and records one
# journal per OD-11 option (a selection: elimination,
# confirmation and the replacement decision) and one per rule (an elimination alone, as an optimizer round records),
# through the shipped `lightning_selection.journal_selection`. Each journal is then replayed by the shipped
# `replay_selection` twice and once more after a JSON round trip; every replay must give the same decision and the
# recorded decision hash (SC-021), and the recorded decision must equal `select` run directly on the same draws.
# `replay_selection` refuses a journal whose recomputed decision hash differs, so a broken replay aborts the run
# (no record is written) rather than being counted; the tallies count byte-identical decisions across the three
# replays and agreement with the direct run.


def _decision_bytes(decision: Mapping) -> bytes:  # canonical JSON of a decision or a journal
    return json.dumps(decision, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()


def journal_replay(journal: Mapping, direct: Mapping) -> dict:
    """Replay one recorded journal twice and after a JSON round trip; compare decisions, hashes and the direct run."""
    first, second = sel.replay_selection(journal), sel.replay_selection(journal)
    again = sel.replay_selection(json.loads(json.dumps(journal)))
    decisions = {_decision_bytes(r['decision']) for r in (first, second, again)}
    return {'identical': len(decisions) == 1 and first['sha256'] == second['sha256'] == again['sha256']
                         == journal['decisionSha256'],
            'matchesDirect': decisions == {_decision_bytes(direct)}}


def replay_cell(*, seed: int, rho: float, correlation: float, scenario: str, cap: int, params: dict,
                replicates: int) -> dict:
    """Journals of every configured OD-11 option and rule on one scenario's seeded replicates, each replayed."""
    k = params['challengers']
    setup = selection_setup(rho=rho, correlation=correlation, scenario=scenario, cap=cap, params=params)
    label = f'replay/rho={rho!r}/c={correlation!r}/{scenario}/cap={cap!r}'
    frozen = {'scenario': 'sha256:' + hashlib.sha256(label.encode()).hexdigest()}
    challengers = [f'c{i}' for i in range(k)]
    options = {key: {'journals': 0, 'identical': 0, 'matchesDirect': 0, 'replaced': 0} for key in setup.configs}
    rules = {}
    for key, arguments in setup.arguments.items():
        rules.setdefault(arguments['rule'], key)   # an elimination journal per rule, on its first option's slice
    eliminations = {rule: {'journals': 0, 'identical': 0, 'matchesDirect': 0} for rule in rules}
    digest, sample = hashlib.sha256(), None
    for index in range(replicates):
        draws = SelectionDraws(setup.model, seed=seed, label=label, index=index, repetitions=setup.repetitions,
                               confirmation=setup.confirmation_prompts, baseline_prompts=1)
        names = {'incumbent': 0, **{f'c{i}': j for i, j in enumerate(draws.order)}}
        evaluate = _evaluator(draws, names)
        seeds = {'simulation': seed, 'replicate': index}
        runs = [(key, 'incumbent', True) for key in setup.configs] + [(key, None, False) for key in rules.values()]
        for key, incumbent, confirm in runs:
            arguments, config = setup.arguments[key], setup.configs[key]
            journal = sel.journal_selection(arguments, incumbent, challengers, evaluate, seeds=seeds, frozen=frozen,
                                            confirm=confirm)
            if confirm:
                direct = sel.select(config, incumbent, challengers, evaluate)
                tally = options[key]
                tally['replaced'] += direct['replaced']
            else:
                direct = {'rule': config.rule, 'incumbent': None,
                          'elimination': sel.eliminate(config, None, challengers, evaluate)}
                tally = eliminations[config.rule]
            outcome = journal_replay(journal, direct)
            tally['journals'] += 1
            tally['identical'] += outcome['identical']
            tally['matchesDirect'] += outcome['matchesDirect']
            journal_sha = sel.journal_sha256(journal)
            digest.update(f'{journal_sha} {journal["decisionSha256"]}\n'.encode())
            size = len(_decision_bytes(journal))
            if sample is None or size < sample['size']:
                sample = {'size': size, 'journal': journal}
    return {'scenario': scenario, 'rho': rho, 'correlation': correlation, 'cap': cap,
            'refused': setup.refused, 'options': options, 'eliminations': eliminations,
            'journalsDigest': 'sha256:' + digest.hexdigest() if setup.configs else None,
            'sampleJournal': sample}


def replay_summary(cells: list[dict]) -> dict:
    """Totals over every cell: journals recorded, replayed identically and equal to the direct decision."""
    tallies = [t for c in cells for group in ('options', 'eliminations') for t in c[group].values()]
    journals = sum(t['journals'] for t in tallies)
    identical = sum(t['identical'] for t in tallies)
    direct = sum(t['matchesDirect'] for t in tallies)
    return {'journals': journals, 'selectionJournals': sum(t['journals'] for c in cells for t in c['options'].values()),
            'eliminationJournals': sum(t['journals'] for c in cells for t in c['eliminations'].values()),
            'replayedIdentically': identical, 'matchingDirect': direct,
            'allIdentical': journals > 0 and identical == journals, 'allMatchDirect': journals > 0 and direct == journals}


def _replay(args: argparse.Namespace) -> dict:
    if args.challengers > args.max_candidates:
        raise ValueError('--challengers must not exceed --max-candidates (OD-7)')
    params = vars(args)
    cells = [replay_cell(seed=args.seed, rho=rho, correlation=c, scenario=s, cap=cap, params=params,
                         replicates=args.replicates)
             for rho in args.rho for c in args.correlation for s in args.scenario for cap in args.cap]
    samples = [(cell.pop('sampleJournal'), cell) for cell in cells]
    sample = min(((s, c) for s, c in samples if s is not None), key=lambda t: t[0]['size'], default=None)
    recorded = None if sample is None else {
        'cell': {key: sample[1][key] for key in ('scenario', 'rho', 'correlation', 'cap')},
        'journal': sample[0]['journal'], 'journalSha256': sel.journal_sha256(sample[0]['journal'])}
    return {'scenarios': cells, 'summary': replay_summary(cells), 'sampleJournal': recorded}


# --- gate B (SPEC-091 T007) ---------------------------------------------------------------------------------------
#
# Item model. A gate B item runs in every 2x2 cell (within-item design, SPEC-091 REQ-013 (a)). Item i has a latent
# z_i = sqrt(lambda) w_k + sqrt(1 - lambda) v_i, with w_k shared by the items of its class k (item-level clustering,
# lambda the class share) and v_i its own; in cell j its per-rollout call probability is
# p_ij = Phi(mu_j + s (sqrt(c) z_i + sqrt(1 - c) e_ij)). s is calibrated so the shipped cell's within-item
# correlation of calls is rho (0.41 to 0.81), c is the cross-cell latent correlation, and mu_j so that cell j's item
# outcome rate is the scenario's: majority call (2 of 3) on recall-labelled items, any call (1 of 3) on
# `tool-unnecessary` items (OD-17 (d)). z_i is N(0, 1) whatever lambda, so the cell rates do not depend on it.

GATE_B_ANALYSES = ('exact-mcnemar', 'logistic-mixed', 'sign-flip')
GATE_B_SCENARIOS = ('null', 'description', 'hook', 'additive', 'interaction', 'fp-boundary')


def _any_call(p: float) -> float:
    return 1 - (1 - p) ** 3


def _outcome_location(rate: float, scale: float, outcome: Callable[[float], float]) -> float:
    return _bisect_increasing(lambda mu: _normal_mean(lambda z: outcome(_PHI.cdf(mu + scale * z))), rate, -40, 40)


@lru_cache(maxsize=None)
def _scale_for(rho: float, rate: float, outcome_name: str) -> float:
    """The scale s at which an item whose ``outcome_name`` rate is ``rate`` has within-item correlation ``rho``."""
    outcome = {'majority': _majority, 'any': _any_call}[outcome_name]

    def correlation(scale):
        location = _outcome_location(rate, scale, outcome)
        mean = _normal_mean(lambda z: _PHI.cdf(location + scale * z))
        second = _normal_mean(lambda z: _PHI.cdf(location + scale * z) ** 2)
        return (second - mean * mean) / (mean * (1 - mean))
    return _bisect_increasing(correlation, rho, 0.0, 50.0)


@dataclass(frozen=True)
class GateBModel:
    recall_scale: float
    unnecessary_scale: float
    correlation: float
    class_share: float
    recall: tuple[float, ...]       # mu per cell, in gate_b.CELLS order, for recall-labelled items (majority call)
    unnecessary: tuple[float, ...]  # mu per cell for `tool-unnecessary` items (any call)

    def p(self, location: float, scale: float, z: float, e: float) -> float:
        c = self.correlation
        return _PHI.cdf(location + scale * (math.sqrt(c) * z + math.sqrt(1 - c) * e))

    def contrast_positive(self, plus, minus) -> float:
        """P(an unnecessary item's within-item contrast is positive): the share OD-8's paired bound targets."""
        index = {cell: k for k, cell in enumerate(gate_b.CELLS)}
        scale = self.unnecessary_scale
        shared, own = math.sqrt(self.correlation) * scale, math.sqrt(1 - self.correlation) * scale

        def given(z):
            q = [_normal_mean(lambda e: _any_call(_PHI.cdf(mu + shared * z + own * e))) for mu in self.unnecessary]
            total = 0.0
            for pattern in range(16):
                bits = [(pattern >> k) & 1 for k in range(4)]
                if sum(bits[index[c]] for c in plus) - sum(bits[index[c]] for c in minus) > 0:
                    prob = 1.0
                    for k in range(4):
                        prob *= q[k] if bits[k] else 1 - q[k]
                    total += prob
            return total
        return _normal_mean(given)


def gate_b_model(*, rho: float, correlation: float, class_share: float, recall: Mapping[str, float],
                 unnecessary: Mapping[str, float]) -> GateBModel:
    """Scales calibrated separately, so both item kinds have within-item correlation ``rho`` in the shipped cell."""
    recall_scale = _scale_for(rho, recall[gate_b.SHIPPED_CELL], 'majority')
    fp_scale = _scale_for(rho, unnecessary[gate_b.SHIPPED_CELL], 'any')
    return GateBModel(recall_scale, fp_scale, correlation, class_share,
                      tuple(_outcome_location(recall[c], recall_scale, _majority) for c in gate_b.CELLS),
                      tuple(_outcome_location(unnecessary[c], fp_scale, _any_call) for c in gate_b.CELLS))


def gate_b_rates(scenario: str, params: dict) -> tuple[dict, dict]:
    """Recall and false-positive rates per cell (``fp-boundary`` is set by ``fp_boundary_rates``).

    Recall: shipped ``recall_base``; ``description``/``hook`` raise the factor's two cells by ``effect``; ``additive``
    both; ``interaction`` adds ``eta`` to the both-levers cell on top of ``additive`` (the recall TOST boundary).
    False positives: ``fp_base`` everywhere; ``description``/``hook`` raise the factor's cells by ``fp_margin`` (a
    clear inferiority, whose share of positive contrasts exceeds the margin); ``interaction`` raises the both-levers
    cell by ``eta`` (the false-positive TOST boundary)."""
    base, effect, eta = params['recall_base'], params['effect'], params['eta']
    up = {'description': ('use-case-first',), 'hook': ('present',), 'additive': ('use-case-first', 'present'),
          'interaction': ('use-case-first', 'present'), 'null': (), 'fp-boundary': ()}[scenario]
    recall, fp = {}, {}
    for cell in gate_b.CELLS:
        description, hook = cell.split('/')
        recall[cell] = base + effect * ((description in up) + (hook in up))
        raised = ((scenario == 'description' and description == 'use-case-first')
                  or (scenario == 'hook' and hook == 'present'))
        fp[cell] = params['fp_base'] + (params['fp_margin'] if raised else 0.0)
    if scenario == 'interaction':
        recall['use-case-first/present'] += eta
        fp['use-case-first/present'] += eta
    return recall, fp


def fp_boundary_rates(*, rho: float, correlation: float, class_share: float, params: dict) -> dict:
    """False-positive rates whose description contrast is positive on exactly ``fp_margin`` of the items: the least
    favourable null of the OD-9 noninferiority bound. The use-case-first cells move by the amount found by bisection,
    down when the equal-rate share already exceeds the margin (weakly correlated cells) and up otherwise; recall
    stays null."""
    recall, _ = gate_b_rates('null', params)

    def share(raise_by):
        fp = {c: params['fp_base'] + (raise_by if c.startswith('use-case-first') else 0.0) for c in gate_b.CELLS}
        model = gate_b_model(rho=rho, correlation=correlation, class_share=class_share, recall=recall, unnecessary=fp)
        return model.contrast_positive(*gate_b.CONTRASTS['description'])
    lo, hi = -params['fp_base'] + 1e-6, 1 - params['fp_base'] - 1e-6   # the share increases with the shift
    for _ in range(30):
        mid = (lo + hi) / 2
        if share(mid) < params['fp_margin']:
            lo = mid
        else:
            hi = mid
    return {c: params['fp_base'] + (hi if c.startswith('use-case-first') else 0.0) for c in gate_b.CELLS}


def gate_b_truth(recall: Mapping[str, float]) -> dict:
    """Main effects as the mean over the other factor of the cell differences, and the difference of differences."""
    ca, cp = recall['current/absent'], recall['current/present']
    ua, up = recall['use-case-first/absent'], recall['use-case-first/present']
    return {'description': (ua + up - ca - cp) / 2, 'hook': (cp + up - ca - ua) / 2, 'interaction': up + ca - cp - ua}


def gate_b_draws(model: GateBModel, *, seed: int, label: str, index: int, recall_items: int, unnecessary_items: int,
                 classes: int) -> dict:
    """Call counts (0 to 3) per item and cell, in gate_b.CELLS order, for recall-labelled and unnecessary items;
    item i is in class i mod ``classes``."""
    rng = replicate_rng(seed, label, index)
    lam = model.class_share
    shared = [rng.normalvariate(0.0, 1.0) for _ in range(classes)]
    out = {'recall': [], 'unnecessary': []}
    for kind, count, locations, scale in (('recall', recall_items, model.recall, model.recall_scale),
                                          ('unnecessary', unnecessary_items, model.unnecessary,
                                           model.unnecessary_scale)):
        for i in range(count):
            z = math.sqrt(lam) * shared[i % classes] + math.sqrt(1 - lam) * rng.normalvariate(0.0, 1.0)
            row = []
            for location in locations:
                p = model.p(location, scale, z, rng.normalvariate(0.0, 1.0))
                row.append(sum(1 for _ in range(3) if rng.random() < p))
            out[kind].append(row)
    return out


# Effect coding of the 2x2 in gate_b.CELLS order: intercept, description (+-1/2), hook (+-1/2), interaction (+-1).
_GLMM_DESIGN = tuple((1.0, (0.5 if c.startswith('use-case-first') else -0.5), (0.5 if c.endswith('present') else -0.5),
                      (0.5 if c.startswith('use-case-first') else -0.5) * (0.5 if c.endswith('present') else -0.5) * 4)
                     for c in gate_b.CELLS)


def _sigmoid_softplus(eta: float) -> tuple[float, float]:
    """(1 / (1 + e^-eta), log(1 + e^eta)), numerically stable."""
    if eta >= 0:
        tail = math.exp(-eta)
        return 1 / (1 + tail), eta + math.log1p(tail)
    tail = math.exp(eta)
    return tail / (1 + tail), math.log1p(tail)


def _pattern_mode(linear: list[float], ys: list[int], sigma: float) -> float:
    """The mode of an item's random intercept u given its outcome pattern: the root of the strictly decreasing
    h'(u) = sum_j [y_j - sigmoid(eta_j + u)] - u / sigma^2, by Newton safeguarded with a bracket (a plain Newton step
    overshoots where the curvature is tiny)."""
    def slope_curvature(u):
        slope, curvature = -u / sigma ** 2, -1 / sigma ** 2
        for eta, y in zip(linear, ys):
            p, _ = _sigmoid_softplus(eta + u)
            slope += y - p
            curvature -= p * (1 - p)
        return slope, curvature
    lo, hi = -1.0, 1.0
    while slope_curvature(lo)[0] < 0:
        lo *= 2
    while slope_curvature(hi)[0] > 0:
        hi *= 2
    u = 0.0 if lo < 0.0 < hi else (lo + hi) / 2
    for _ in range(200):
        slope, curvature = slope_curvature(u)
        if slope > 0:
            lo = u
        else:
            hi = u
        candidate = u - slope / curvature
        if not lo < candidate < hi:
            candidate = (lo + hi) / 2               # bisection when Newton leaves the bracket
        if abs(candidate - u) < 1e-13 or hi - lo < 1e-13:
            return candidate
        u = candidate
    return u


def _laplace(theta: list[float], patterns: Mapping[int, int]) -> tuple[float, list[float]]:
    """Laplace-approximated log-likelihood (lme4 glmer's default, nAGQ = 1) of the logistic model with an item
    random intercept u ~ N(0, sigma^2), over the counts of the 16 per-item outcome patterns, and its exact gradient
    (envelope theorem at the mode plus the derivative of the curvature term through the mode)."""
    beta, log_sigma = theta[:4], theta[4]
    sigma2 = math.exp(2 * log_sigma)
    linear = [sum(b * r for b, r in zip(beta, row)) for row in _GLMM_DESIGN]
    total, grad = 0.0, [0.0] * 5
    for pattern, count in patterns.items():
        ys = [(pattern >> k) & 1 for k in range(4)]
        u = _pattern_mode(linear, ys, math.sqrt(sigma2))
        h, dh = -u * u / (2 * sigma2) - log_sigma, [0.0] * 5   # (the constants of the prior and Laplace cancel)
        curvature, d_curv, d_curv_u, cross = 1 / sigma2, [0.0] * 5, 0.0, [0.0] * 5
        for eta, row, y in zip(linear, _GLMM_DESIGN, ys):
            p, softplus = _sigmoid_softplus(eta + u)
            w = p * (1 - p)
            h += (eta + u) * y - softplus
            curvature += w
            d_curv_u += w * (1 - 2 * p)
            for a in range(4):
                dh[a] += (y - p) * row[a]
                d_curv[a] += w * (1 - 2 * p) * row[a]
                cross[a] -= w * row[a]
        dh[4] = u * u / sigma2 - 1
        d_curv[4] = -2 / sigma2
        cross[4] = 2 * u / sigma2
        total += count * (h - 0.5 * math.log(curvature))
        for a in range(5):
            du = cross[a] / curvature                       # d mode / d theta_a
            grad[a] += count * (dh[a] - 0.5 * (d_curv[a] + d_curv_u * du) / curvature)
    return total, grad


def _laplace_hessian(theta: list[float], patterns: Mapping[int, int], step: float = 1e-5) -> list[list[float]]:
    """Central finite differences of the exact gradient, symmetrized."""
    columns = []
    for a in range(5):
        up, down = list(theta), list(theta)
        up[a] += step
        down[a] -= step
        g_up, g_down = _laplace(up, patterns)[1], _laplace(down, patterns)[1]
        columns.append([(u - d) / (2 * step) for u, d in zip(g_up, g_down)])
    return [[(columns[a][b] + columns[b][a]) / 2 for b in range(5)] for a in range(5)]


def _solve(matrix: list[list[float]], vector: list[float]) -> list[float] | None:
    """Gaussian elimination with partial pivoting; None when singular."""
    n = len(vector)
    a = [list(row) + [vector[i]] for i, row in enumerate(matrix)]
    for col in range(n):
        pivot = max(range(col, n), key=lambda r: abs(a[r][col]))
        if abs(a[pivot][col]) < 1e-12:
            return None
        a[col], a[pivot] = a[pivot], a[col]
        for r in range(n):
            if r != col:
                factor = a[r][col] / a[col][col]
                for k in range(col, n + 1):
                    a[r][k] -= factor * a[col][k]
    return [a[i][n] / a[i][i] for i in range(n)]


_LOG_SIGMA_BOUNDS = (-8.0, 4.0)


_NEWTON_DECREMENT = 1e-9


def logistic_mixed(patterns: Mapping[int, int], *, iterations: int = 200) -> dict | None:
    """Maximum-likelihood fit, under the Laplace approximation, of the effect-coded logistic model with an item random
    intercept, by damped Newton (Levenberg-Marquardt) with log sigma kept within ``_LOG_SIGMA_BOUNDS`` and the
    convergence test on the gradient projected onto that bound, or on the Newton decrement over the free parameters
    (beta alone when log sigma is held by its bound) at a positive definite information: once the predicted gain
    g' (-H)^-1 g / 2 is below 1e-9 log-likelihood units, further steps are lost in the rounding of the value (about
    1e-12 here) and would be rejected until the damping runs off. That stop takes one undamped Newton step on the free
    parameters, kept only when the value does not fall and the gradient does not grow, so that a well-determined
    optimum is reached whichever iterate a platform's rounding stopped at; if the projected gradient still exceeds
    1e-6, the likelihood is flat in a direction (log sigma, near a singular fit) and the estimates are not settled.
    Returns the estimates and Wald standard errors from the observed information, or None when it does not converge
    or settle, the information is not positive definite, or the estimates run off (separation): the analysis then
    does not reject, and the failure is counted."""
    n = sum(patterns.values())
    rate = min(max(sum(c * bin(p).count('1') for p, c in patterns.items()) / (4 * n), 1e-3), 1 - 1e-3)
    theta = [math.log(rate / (1 - rate)), 0.0, 0.0, 0.0, 0.0]
    low, high = _LOG_SIGMA_BOUNDS
    value, grad = _laplace(theta, patterns)
    hess, damping = _laplace_hessian(theta, patterns), 1e-3

    def blocked(at, gradient):
        return (at[4] <= low + 1e-12 and gradient[4] < 0) or (at[4] >= high - 1e-12 and gradient[4] > 0)

    def largest(at, gradient):   # the largest component of the gradient projected onto the bounds
        return max(abs(g) for k, g in enumerate(gradient) if k < 4 or not blocked(at, gradient))
    for _ in range(iterations):
        if largest(theta, grad) < 1e-7:
            break
        free = 4 if blocked(theta, grad) else 5
        information = [[-hess[i][j] for j in range(free)] for i in range(free)]
        newton = _solve(information, grad[:free]) if _positive_definite(information) else None
        if newton is not None and math.fsum(g * d for g, d in zip(grad, newton)) / 2 < _NEWTON_DECREMENT:
            polished = [t + d for t, d in zip(theta, newton)] + theta[free:]
            polished[4] = min(max(polished[4], low), high)
            polished_value, polished_grad = _laplace(polished, patterns)
            if (math.isfinite(polished_value) and polished_value >= value - 1e-9
                    and largest(polished, polished_grad) <= largest(theta, grad)):
                theta, value, grad = polished, polished_value, polished_grad
                hess = _laplace_hessian(theta, patterns)
            if largest(theta, grad) > 1e-6:
                return None   # flat in a direction: no settled optimum to report
            break
        step = _solve([[-h + (damping if i == j else 0.0) for j, h in enumerate(row)] for i, row in enumerate(hess)],
                      grad)
        if step is None:
            damping *= 10
            continue
        candidate = [t + d for t, d in zip(theta, step)]
        candidate[4] = min(max(candidate[4], low), high)
        new_value, new_grad = _laplace(candidate, patterns)
        if math.isfinite(new_value) and new_value >= value - 1e-12:
            theta, value, grad = candidate, new_value, new_grad
            hess, damping = _laplace_hessian(theta, patterns), max(damping / 10, 1e-9)
        else:
            damping *= 10
            if damping > 1e12:
                return None
    else:
        return None
    information = [[-h for h in row] for row in hess]
    if not (low + 1e-12 < theta[4] < high - 1e-12):   # sigma on a bound: not stationary in sigma, use the beta block
        information = [row[:4] for row in information[:4]]
    if not _positive_definite(information):
        return None
    size = len(information)
    covariance_columns = [_solve(information, [1.0 if i == j else 0.0 for i in range(size)]) for j in range(size)]
    if any(col is None for col in covariance_columns):
        return None
    if max(abs(b) for b in theta[:4]) > 15 or max(covariance_columns[j][j] for j in range(4)) > 1e4:
        return None   # (quasi-)separation: the estimates run off to infinity and are not identified
    return {'beta': theta[:4], 'sigma': math.exp(theta[4]),
            'se': [math.sqrt(covariance_columns[j][j]) for j in range(4)]}


def _positive_definite(matrix: list[list[float]]) -> bool:
    """Whether a symmetric matrix is positive definite (its Cholesky factorization succeeds)."""
    n = len(matrix)
    factor = [[0.0] * n for _ in range(n)]
    for i in range(n):
        for j in range(i + 1):
            total = matrix[i][j] - math.fsum(factor[i][k] * factor[j][k] for k in range(j))
            if i == j:
                if total <= 0:
                    return False
                factor[i][i] = math.sqrt(total)
            else:
                factor[i][j] = total / factor[j][j]
    return True


def sign_flip_pvalue(values: list[int]) -> float:
    """Exact one-sided sign-flip permutation p-value of the sum of item-level contrasts (values in -2..2)."""
    magnitudes = {1: 0, 2: 0}
    for v in values:
        if v:
            magnitudes[abs(v)] += 1
    observed = sum(values)
    n1, n2 = magnitudes[1], magnitudes[2]
    hits = 0
    tail_one = [0] * (n1 + 2)
    for k in range(n1, -1, -1):
        tail_one[k] = tail_one[k + 1] + math.comb(n1, k)
    for k2 in range(n2 + 1):
        # sum = (2 k1 - n1) + 2 (2 k2 - n2) >= observed  <=>  k1 >= (observed - 2 (2 k2 - n2) + n1) / 2
        need = math.ceil((observed - 2 * (2 * k2 - n2) + n1) / 2)
        hits += math.comb(n2, k2) * tail_one[min(max(need, 0), n1 + 1)]
    return hits / 2 ** (n1 + n2)


def gate_b_analyse(draws: dict, params: dict) -> dict:
    """Every candidate analysis of one replicate: the two recall main effects (one-sided p-values, Holm at the OD-19
    alpha), the false-positive noninferiority bound per effect (unadjusted, the same for every analysis), and the
    TOST of the interaction on both metrics."""
    cells = gate_b.CELLS
    labels = {f'r{i}': 'tool-necessary' for i in range(len(draws['recall']))}
    labels.update({f'f{i}': gate_b.UNNECESSARY for i in range(len(draws['unnecessary']))})
    outcomes = {cell: {} for cell in cells}
    for kind, prefix, rule in (('recall', 'r', 2), ('unnecessary', 'f', 1)):   # OD-17 (d)
        for i, row in enumerate(draws[kind]):
            for cell, calls in zip(cells, row):
                outcomes[cell][f'{prefix}{i}'] = calls >= rule
    alpha, family_alpha = params['gate_b_alpha'], params['family_alpha']
    effects = {name: gate_b._effect(outcomes, plus, minus, labels, alpha=family_alpha)
               for name, (plus, minus) in gate_b.CONTRASTS.items()}
    recall_ids = [i for i, label in labels.items() if label != gate_b.UNNECESSARY]
    pvalues = {'exact-mcnemar': {name: effect['recall']['pValue'] for name, effect in effects.items()}}
    contrasts = {name: [sum(outcomes[c][i] for c in plus) - sum(outcomes[c][i] for c in minus) for i in recall_ids]
                 for name, (plus, minus) in gate_b.CONTRASTS.items()}
    pvalues['sign-flip'] = {name: sign_flip_pvalue(values) for name, values in contrasts.items()}
    patterns: dict[int, int] = {}
    for i in recall_ids:
        key = sum(1 << k for k, cell in enumerate(cells) if outcomes[cell][i])
        patterns[key] = patterns.get(key, 0) + 1
    fit = logistic_mixed(patterns)
    column = {'description': 1, 'hook': 2}
    pvalues['logistic-mixed'] = ({name: 1.0 for name in column} if fit is None else
                                 {name: 1 - _PHI.cdf(fit['beta'][k] / fit['se'][k]) for name, k in column.items()})
    result = {'fitFailed': fit is None, 'analyses': {}}
    for analysis in GATE_B_ANALYSES:
        names = list(gate_b.CONTRASTS)
        rejected = stats.holm_reject([pvalues[analysis][n] for n in names], family_alpha)
        result['analyses'][analysis] = {n: r for n, r in zip(names, rejected)}
    result['fpNoninferior'] = {name: effect['falsePositive']['pairedDifferenceUpperBound'] <= params['fp_margin']
                               for name, effect in effects.items()}
    plus, minus = gate_b.INTERACTION
    result['recallPValues'] = pvalues['exact-mcnemar']
    result['tost'] = {}
    for metric, prefix in (('recall', 'r'), ('falsePositive', 'f')):
        values = [sum(outcomes[c][i] for c in plus) - sum(outcomes[c][i] for c in minus) for i in labels
                  if i.startswith(prefix)]
        result['tost'][metric] = gate_b.tost(values, eta=params['eta'], alpha=alpha)['equivalent']
    return result


_REPLAY_DIGEST = 'd' * 64


def factorial_journal(draws: dict, classes: int) -> dict:
    """A 2x2 run built from one replicate's call counts, as the T012 runner records it: items with their labels and
    classes, and per cell three rollouts per item, the first ``count`` of which call `analyze-work`, the hook context
    shown in the hook-present cells. This is the factorial journal the shipped analysis reads."""
    items, cells = {}, {cell: [] for cell in gate_b.CELLS}
    for kind, prefix, label in (('recall', 'r', 'tool-necessary'), ('unnecessary', 'f', gate_b.UNNECESSARY)):
        for i, row in enumerate(draws[kind]):
            iid = f'{prefix}{i:04d}'
            items[iid] = {'label': label, 'class': f'c{i % classes}', 'nearMiss': False, 'agreed': True}
            for cell, count in zip(gate_b.CELLS, row):
                for rep in (1, 2, 3):
                    cells[cell].append({'item': iid, 'repetition': rep, 'rerun': False, 'called': rep <= count,
                                        'skillInvoked': rep <= count, 'listing': {'skill': True, 'tool': True},
                                        'hookContext': cell.endswith('/present'), 'safetyNotice': False,
                                        'hostCliVersion': 'sim', 'model': 'sim', 'pluginVersion': 'sim',
                                        'serverModel': None})
    return {'items': items, 'cells': cells}


def factorial_replay(draws: dict, result: dict, params: dict) -> dict:
    """SPEC-091 REQ-018 (factorial journal replay): the shipped `lightning_gate_b.factorial` on one replicate's
    journal, twice and after a JSON round trip, must give identical reports; its recall p-values and false-positive
    verdicts and interaction TOST verdicts must equal the simulation's exact McNemar ones (the simulated analysis is
    the shipped one). The digest covers the report's integer, boolean and text fields only: its floats go through
    libm, which differs in the last bits across platforms."""
    protocol = gate_b.GateBProtocol.parse({
        'schema': gate_b.PROTOCOL_SCHEMA, 'alpha': params['gate_b_alpha'], 'rMin': params['r_min'],
        'fMax': params['f_max'], 'familyAlpha': params['family_alpha'], 'fpMargin': params['fp_margin'],
        'eta': params['eta'], 'decisiveCell': 'use-case-first/present', 'outcomeRule': 'd',
        'analysis': 'exact-mcnemar'})
    run = {'specification': gate_b.SPECIFICATION, 'task': gate_b.FACTORIAL_TASK, 'runId': 'simulated-factorial',
           'protocolSha256': _REPLAY_DIGEST, 'promptSet': 'spec091-gate-b-simulated',
           'arms': {cell: _REPLAY_DIGEST for cell in gate_b.CELLS}}
    record = {key: run[key] for key in ('specification', 'task', 'runId', 'protocolSha256')}

    def report(journal):
        return gate_b.factorial(protocol, record, run, journal['items'], journal['cells'], ledger=[], slots=[])
    journal = factorial_journal(draws, params['classes'])
    first, second = report(journal), report(journal)
    again = report(json.loads(json.dumps(journal)))
    canonical = json.dumps(_without_floats(first), sort_keys=True, separators=(',', ':'))
    effects = first['effects'] or {}
    rejected = stats.holm_reject([effects[n]['recall']['pValue'] for n in gate_b.CONTRASTS], params['family_alpha'])
    matches = ({n: effects[n]['recall']['pValue'] for n in gate_b.CONTRASTS} == result['recallPValues']
               and dict(zip(gate_b.CONTRASTS, rejected)) == result['analyses']['exact-mcnemar']
               and {n: first['family'][n]['falsePositiveNoninferior'] for n in gate_b.CONTRASTS}
               == result['fpNoninferior']
               and {m: first['interaction'][m]['tost']['equivalent'] for m in result['tost']} == result['tost'])
    return {'identical': first == second == again, 'status': first['status'],
            'exactFieldsSha256': 'sha256:' + hashlib.sha256(canonical.encode()).hexdigest(),
            'matchesSimulation': matches}


def _without_floats(value):
    """The value with every float dropped (dict entries and list items), for a digest that replays across
    platforms."""
    if isinstance(value, dict):
        return {k: _without_floats(v) for k, v in value.items() if not isinstance(v, float)}
    if isinstance(value, list):
        return [_without_floats(v) for v in value if not isinstance(v, float)]
    return value


def _gate_b_rate(count: int, replicates: int, mc: float) -> dict:
    return {'rate': count / replicates, 'interval': list(mc_interval(count, replicates, mc))}


def gate_b_cell(*, seed: int, rho: float, correlation: float, class_share: float, scenario: str, recall_items: int,
                params: dict, replicates: int) -> dict:
    """One 2x2 scenario: every candidate analysis on the same seeded replicates. Recall main effects: rejection
    rates (Holm at the OD-19 alpha) and, where the true effect is not positive, the type I error; false positives: the
    rate at which noninferiority is declared, a type I error where the true share of items with a positive contrast
    reaches the OD-9 margin; interaction: the TOST equivalence rate, a type I error where |true interaction| >= eta."""
    recall, fp = gate_b_rates(scenario, params)
    if scenario == 'fp-boundary':
        fp = fp_boundary_rates(rho=rho, correlation=correlation, class_share=class_share, params=params)
    model = gate_b_model(rho=rho, correlation=correlation, class_share=class_share, recall=recall, unnecessary=fp)
    truth = gate_b_truth(recall)
    fp_truth = {name: model.contrast_positive(plus, minus) for name, (plus, minus) in gate_b.CONTRASTS.items()}
    fp_interaction = gate_b_truth(fp)['interaction']
    label = (f'gate-b/rho={rho!r}/c={correlation!r}/share={class_share!r}/{scenario}/items={recall_items!r}')
    tallies = {a: {name: 0 for name in gate_b.CONTRASTS} | {'familyFalse': 0} for a in GATE_B_ANALYSES}
    fp_ok = {name: 0 for name in gate_b.CONTRASTS}
    tost_ok = {'recall': 0, 'falsePositive': 0}
    failures, digest, replay = 0, hashlib.sha256(), None
    for index in range(replicates):
        draws = gate_b_draws(model, seed=seed, label=label, index=index, recall_items=recall_items,
                             unnecessary_items=params['unnecessary_items'], classes=params['classes'])
        digest.update(json.dumps([draws['recall'], draws['unnecessary']], separators=(',', ':')).encode() + b'\n')
        result = gate_b_analyse(draws, params)
        if index == 0:
            replay = factorial_replay(draws, result, params)
        failures += result['fitFailed']
        for analysis, rejected in result['analyses'].items():
            for name, value in rejected.items():
                tallies[analysis][name] += value
            tallies[analysis]['familyFalse'] += any(value and truth[name] <= 1e-12 for name, value in rejected.items())
        for name, value in result['fpNoninferior'].items():
            fp_ok[name] += value
        for metric, value in result['tost'].items():
            tost_ok[metric] += value
    mc, independent = params['mc_alpha'], class_share == 0
    limit = params['family_alpha'] if independent else params['family_alpha'] + params['tolerance']

    def assessed(count):
        return assess_rate(count, replicates, limit=limit, upper=True, mc_alpha=mc)
    analyses = {}
    for analysis, t in tallies.items():
        row = {}
        for name in gate_b.CONTRASTS:
            entry = _gate_b_rate(t[name], replicates, mc)
            if truth[name] <= 1e-12:
                entry['typeOneError'] = assessed(t[name])
            row[name] = entry
        row['familyWiseFalseRejection'] = assessed(t['familyFalse']) | {'nullEffects': [
            n for n in gate_b.CONTRASTS if truth[n] <= 1e-12]}
        analyses[analysis] = row
    alpha_limit = params['gate_b_alpha'] if independent else params['gate_b_alpha'] + params['tolerance']
    fp_rows = {}
    for name in gate_b.CONTRASTS:
        entry = _gate_b_rate(fp_ok[name], replicates, mc) | {'truePositiveContrastShare': fp_truth[name]}
        if fp_truth[name] >= params['fp_margin'] - 1e-12:
            entry['typeOneError'] = assess_rate(fp_ok[name], replicates, limit=params['family_alpha'] if independent
                                                else params['family_alpha'] + params['tolerance'], upper=True,
                                                mc_alpha=mc)
        fp_rows[name] = entry
    tost_rows = {}
    for metric, true_value in (('recall', truth['interaction']), ('falsePositive', fp_interaction)):
        entry = _gate_b_rate(tost_ok[metric], replicates, mc) | {'trueInteraction': true_value}
        if abs(true_value) >= params['eta'] - 1e-12:
            entry['typeOneError'] = assess_rate(tost_ok[metric], replicates, limit=alpha_limit, upper=True,
                                                mc_alpha=mc)
        tost_rows[metric] = entry
    return {'scenario': scenario, 'rho': rho, 'correlation': correlation, 'classShare': class_share,
            'recallItems': recall_items, 'unnecessaryItems': params['unnecessary_items'], 'replicates': replicates,
            'recallRates': recall, 'falsePositiveRates': fp, 'truth': truth,
            'withinItemCorrelation': gate_b_icc(model), 'analyses': analyses,
            'falsePositiveNoninferior': fp_rows, 'tost': tost_rows, 'logisticMixedFailures': failures,
            'factorialReplay': replay, 'drawsDigest': 'sha256:' + digest.hexdigest()}


def gate_b_icc(model: GateBModel) -> float:
    """Within-item correlation of the shipped cell's calls, Var(p) / (m (1 - m))."""
    location = model.recall[gate_b.CELLS.index(gate_b.SHIPPED_CELL)]
    mean = _normal_mean(lambda z: _PHI.cdf(location + model.recall_scale * z))
    second = _normal_mean(lambda z: _PHI.cdf(location + model.recall_scale * z) ** 2)
    return (second - mean * mean) / (mean * (1 - mean))


def gate_b_bounds_cell(*, seed: int, rho: float, class_share: float, recall: float, fp: float, params: dict,
                       replicates: int) -> dict:
    """Coverage of the item-level bounds of one gate B run (OD-3 (ii), OD-17 (d)): the exact one-sided lower bound of
    recall (majority call) and upper bound of the false-positive rate (any call), at the OD-3 alpha, with the T003
    item pool; and the rate of `met` (recall bound >= R_min and false-positive bound <= F_max)."""
    k = 3
    recall_pool = pool_for_pass_share(recall, rho=rho, class_share=class_share, repetitions=k)
    fp_pool = pool_for_all_fail_rate(1 - fp, rho=rho, class_share=class_share, repetitions=k)
    n_r, n_f, alpha = params['recall_items_bound'], params['unnecessary_items'], params['gate_b_alpha']
    mc = params['mc_alpha']
    label = f'gate-b-bounds/rho={rho!r}/share={class_share!r}/recall={recall!r}/fp={fp!r}'
    lower = [stats.clopper_pearson_lower(x, n_r, alpha) for x in range(n_r + 1)]
    upper = [stats.clopper_pearson_upper(x, n_f, alpha) for x in range(n_f + 1)]
    covered_r = covered_f = met = 0
    reps_r, reps_f = [], []
    for i in range(replicates):
        r = draw_replicate(recall_pool, seed=seed, label=label + '/recall', index=i, prompts=n_r,
                           classes=params['classes'], repetitions=k)
        f = draw_replicate(fp_pool, seed=seed, label=label + '/fp', index=i, prompts=n_f, classes=params['classes'],
                           repetitions=k)
        reps_r.append(r)
        reps_f.append(f)
        calls_r = sum(1 for c in r.counts if c >= 2)
        calls_f = sum(1 for c in f.counts if c >= 1)
        covered_r += lower[calls_r] <= recall + 1e-12
        covered_f += upper[calls_f] >= fp - 1e-12
        met += lower[calls_r] >= params['r_min'] and upper[calls_f] <= params['f_max']
    independent = class_share == 0
    tolerance = 0.0 if independent else params['tolerance']
    out = {'rho': rho, 'classShare': class_share, 'recall': recall, 'falsePositive': fp,
           'recallLowerBound': {'coverage': assess_rate(covered_r, replicates, limit=1 - alpha - tolerance,
                                                         upper=False, mc_alpha=mc)},
           'falsePositiveUpperBound': {'coverage': assess_rate(covered_f, replicates, limit=1 - alpha - tolerance,
                                                                upper=False, mc_alpha=mc)},
           'met': _gate_b_rate(met, replicates, mc),
           'drawsDigest': draws_digest(reps_r + reps_f)}
    if recall <= params['r_min'] + 1e-12 or fp >= params['f_max'] - 1e-12:   # a null of the intersection-union
        out['met']['typeOneError'] = assess_rate(met, replicates, limit=alpha + tolerance, upper=True, mc_alpha=mc)
    return out


def gate_b_summary(cells: list[dict], bounds: list[dict], params: dict) -> dict:
    """Per analysis, over the family-wise recall checks of the independent-item cells with a null effect (one per
    cell, each at nominal level alpha; in a single-null cell it is that effect's own check, and per-effect checks in
    a double-null cell sit near alpha / 2 under Holm, so pooling them would dilute a liberal analysis): the pooled
    family-wise false rejection rate with its simulation interval, the checks shown above the level with a
    Bonferroni correction over their number, the worst type I error of any cell and effect, and the smallest power,
    with its simulation interval, over the effects present at the OD-7 size (the smallest ``recall_items``); for the
    mixed model, its fit failures (counted as no rejection). The pick for T011 is the analysis, among those whose
    pooled rate is not shown above the OD-19 alpha (its interval at mc_alpha lies not wholly above it) and none of
    whose checks is, with the largest smallest power; ties go to the earlier of GATE_B_ANALYSES, and
    ``powerWithinSimulationError`` lists the analyses whose smallest-power interval overlaps the pick's. Only the
    analyses in ``lightning_gate_b.ANALYSES`` can be frozen by a protocol today. The owner confirms the pick at
    T011."""
    size, level, mc = min(params['recall_items']), params['family_alpha'], params['mc_alpha']
    per = {}
    for analysis in GATE_B_ANALYSES:
        checks, worst, powers = [], 0.0, []
        for cell in cells:
            row = cell['analyses'][analysis]
            where = {'scenario': cell['scenario'], 'rho': cell['rho'], 'correlation': cell['correlation'],
                     'classShare': cell['classShare'], 'recallItems': cell['recallItems']}
            for name in gate_b.CONTRASTS:
                if 'typeOneError' in row[name]:
                    worst = max(worst, row[name]['typeOneError']['rate'])
                elif cell['recallItems'] == size and cell['scenario'] in ('description', 'hook', 'additive'):
                    powers.append((row[name]['rate'], row[name]['interval']))
            family = row['familyWiseFalseRejection']
            if family['nullEffects']:
                worst = max(worst, family['rate'])
                if cell['classShare'] == 0:
                    checks.append((where | {'nullEffects': family['nullEffects']},
                                   round(family['rate'] * cell['replicates']), cell['replicates']))
        shown_above = [where for where, count, n in checks
                       if mc_interval(count, n, mc / len(checks))[0] > level]
        hits, draws = sum(c for _, c, _ in checks), sum(n for _, _, n in checks)
        pooled = [hits / draws, list(mc_interval(hits, draws, mc))] if checks else None
        low = min(powers) if powers else None
        per[analysis] = {'pooledFamilyWiseFalseRejection': pooled, 'independentNullChecks': len(checks),
                         'pooledWithinLevel': pooled is not None and pooled[1][0] <= level,
                         'shownAboveLevel': shown_above, 'worstTypeOneError': worst,
                         'minPower': low[0] if low else None, 'minPowerInterval': low[1] if low else None,
                         'shippedInLightningGateB': analysis in gate_b.ANALYSES}
    failures = sum(c['logisticMixedFailures'] for c in cells)
    per['logistic-mixed']['fitFailures'] = failures
    valid = [a for a in GATE_B_ANALYSES if per[a]['pooledWithinLevel'] and not per[a]['shownAboveLevel']
             and per[a]['minPower'] is not None]
    pick = max(valid, key=lambda a: (per[a]['minPower'], -GATE_B_ANALYSES.index(a))) if valid else None
    close = [] if pick is None else [a for a in valid if a != pick
                                     and per[a]['minPowerInterval'][1] >= per[pick]['minPowerInterval'][0]]
    fp_errors = [{'scenario': c['scenario'], 'rho': c['rho'], 'correlation': c['correlation'],
                  'classShare': c['classShare'], 'effect': name, 'truePositiveContrastShare':
                  row['truePositiveContrastShare'], 'rate': row['typeOneError']['rate'],
                  'shownAboveLevel': row['typeOneError']['shownOutside']}
                 for c in cells for name, row in sorted(c['falsePositiveNoninferior'].items()) if 'typeOneError' in row]
    tost = [{'scenario': c['scenario'], 'rho': c['rho'], 'correlation': c['correlation'],
             'classShare': c['classShare'], 'recallItems': c['recallItems'], 'metric': m,
             'trueInteraction': row['trueInteraction'], 'equivalence': row['rate'],
             'typeOneError': row.get('typeOneError', {}).get('rate')}
            for c in cells for m, row in sorted(c['tost'].items())]
    coverage = [{'rho': b['rho'], 'classShare': b['classShare'], 'recall': b['recall'], 'falsePositive':
                 b['falsePositive'], 'recallCoverage': b['recallLowerBound']['coverage']['rate'],
                 'falsePositiveCoverage': b['falsePositiveUpperBound']['coverage']['rate'],
                 'met': b['met']['rate'], 'metTypeOneError': b['met'].get('typeOneError', {}).get('rate')}
                for b in bounds]
    zero_change = [{'scenario': c['scenario'], 'rho': c['rho'], 'correlation': c['correlation'],
                    'classShare': c['classShare'], 'effect': name,
                    'truePositiveContrastShare': row['truePositiveContrastShare'], 'declared': row['rate'],
                    'interval': row['interval'],
                    'kind': 'typeOneError' if 'typeOneError' in row else 'power'}
                   for c in cells for name, row in sorted(c['falsePositiveNoninferior'].items())
                   if abs(gate_b_truth(c['falsePositiveRates'])[name]) <= 1e-12]
    replay = [c['factorialReplay'] for c in cells]
    return {'analyses': per, 'pick': pick, 'powerWithinSimulationError': close, 'od7Items': size,
            'pickRule': 'among the analyses whose family-wise recall false rejection rate, pooled over the '
                        'independent-item cells with a null effect, is not shown above the OD-19 alpha at the record '
                        'mc_alpha, and none of whose cells is (Bonferroni over the cells), the largest smallest '
                        'power over the effects present at the '
                        'OD-7 size; ties to the earlier analysis; an analysis outside lightning_gate_b.ANALYSES needs '
                        'a shipped port before a protocol can freeze it; the owner confirms at T011',
            'falsePositiveNoninferiorAtZeroChange': zero_change,
            'falsePositiveNoninferiority': fp_errors, 'tost': tost, 'bounds': coverage,
            'factorialReplay': {'cells': len(replay), 'allIdentical': all(r['identical'] for r in replay),
                                'allMatchSimulation': all(r['matchesSimulation'] for r in replay)}}


def _bound_grid(args: argparse.Namespace) -> list[tuple[float, float]]:
    """(recall, false-positive rate) pairs: each recall at F_max / 2, then each false-positive rate at the largest
    recall, without repeats."""
    pairs = [(r, args.f_max / 2) for r in args.bound_recall] + [(max(args.bound_recall), f) for f in args.bound_fp]
    return list(dict.fromkeys(pairs))


def _gate_b(args: argparse.Namespace) -> dict:
    if args.replicates < 2 or args.test_replicates < 2:
        raise ValueError('--gate-b needs at least two replicates')
    params = vars(args)
    bounds = [gate_b_bounds_cell(seed=args.seed, rho=rho, class_share=share, recall=r, fp=f, params=params,
                                 replicates=args.test_replicates)
              for rho in args.rho for share in args.class_share for r, f in
              _bound_grid(args)]
    # The larger item counts (OD-18: eta 0.20 needs OD-7 = 300) serve the interaction's TOST, whose size and power
    # the null and interaction scenarios give; every scenario runs at the OD-7 size.
    sizes = {s: args.recall_items if s in ('null', 'interaction') else [min(args.recall_items)]
             for s in args.gate_b_scenario}
    cells = [gate_b_cell(seed=args.seed, rho=rho, correlation=c, class_share=share, scenario=s, recall_items=n,
                         params=params, replicates=args.replicates)
             for rho in args.rho for c in args.correlation for share in args.class_share
             for s in args.gate_b_scenario for n in sizes[s]]
    return {'bounds': bounds, 'scenarios': cells, 'summary': gate_b_summary(cells, bounds, params)}


# --- pilot re-run (T019; REQ-009, REQ-017) ------------------------------------------------------------------------
#
# ``--all --pilot`` re-runs T004 to T006 with the gate A noise pilot's parameters: each mode reads its committed
# parameters file and only the pilot-measured values are replaced, the within-prompt correlation (the pilot's
# point estimate and both ends of its interval, as a sensitivity grid) and, for selection, the cost ratio. The
# pilot's ICC(1) over its prompts is used as the marginal rho (the module docstring leaves this mapping to T019; the
# record states it). It then sizes the slices from the pilot through the shipped `lightning_selection.configure`
# under the OD-11 option (halving, test (a), gamma 0.001; T001 addendum 2026-11-29) and the T006 values of OD-3,
# OD-4, OD-7 and OD-16, at each simulated OD-4 cap: the confirmation slice from the discordance point estimate
# (REQ-009) and, as sensitivity, from its exact upper bound; r* at the rho point and interval ends.

PILOT_SCHEMA = 'braid-lightning-noise-pilot/v0.1'
SIZING_SCHEMA = 'braid-lightning-sizing-input/v0.1'   # scripts.spec090_pilot.SIZING_SCHEMA
PILOT_MODES = ('gate-a', 'all-fail', 'selection')
OD11_OPTION = {'rule': 'halving', 'test': 'a', 'gamma': 0.001}   # T001 addendum (2026-11-29)


def load_pilot(path: Path) -> dict:
    """The sizing input of a complete T020 noise-pilot report; refused unless it can size (REQ-009)."""
    data = path.read_bytes()
    try:
        report = json.loads(data)
    except ValueError as error:
        raise ValueError(f'--pilot {_display_path(path)}: not JSON ({error})') from None
    if not isinstance(report, dict) or report.get('schema') != PILOT_SCHEMA:
        raise ValueError(f'--pilot: schema must be {PILOT_SCHEMA!r}')
    if report.get('task') != 'T020' or report.get('complete') is not True:
        raise ValueError('--pilot: not a complete T020 gate A noise-pilot report')
    sizing = (report.get('estimates') or {}).get('sizingInput')
    if not isinstance(sizing, dict) or sizing.get('schema') != SIZING_SCHEMA:
        raise ValueError(f'--pilot: sizingInput schema must be {SIZING_SCHEMA!r}')
    if sizing.get('refused') is not None:
        raise ValueError(f'--pilot: the sizing input is refused ({sizing["refused"]!r})')
    rho = _open_unit('rho', sizing.get('rho'))
    interval = (sizing.get('intervals') or {}).get('rho')
    if not isinstance(interval, list) or len(interval) != 2:
        raise ValueError('--pilot: sizingInput.intervals.rho must be [lower, upper]')
    lower, upper = (_open_unit('rho interval end', v) for v in interval)
    if not lower <= rho <= upper:
        raise ValueError(f'--pilot: rho {rho} lies outside its interval {interval}')
    discordance = _real('discordance', sizing.get('discordance'))
    bound = _real('discordance_upper', sizing.get('discordance_upper'))
    if not 0.0 <= discordance <= bound <= 1.0:
        raise ValueError(f'--pilot: need 0 <= discordance {discordance} <= discordance_upper {bound} <= 1')
    cost_ratio = _real('cost_ratio', sizing.get('cost_ratio'))
    if cost_ratio <= 0.0:
        raise ValueError(f'--pilot: cost_ratio must be positive, got {cost_ratio!r}')
    return {'path': _display_path(path), 'sha256': 'sha256:' + hashlib.sha256(data).hexdigest(),
            'runId': report.get('runId'), 'rho': rho, 'rhoInterval': [lower, upper], 'discordance': discordance,
            'discordanceUpper': bound, 'costRatio': cost_ratio}


def pilot_sizing(pilot: dict, params: dict) -> dict:
    """Confirmation and elimination slice sizes from the pilot (REQ-009) under the OD-11 option, per OD-4 cap."""
    margin = params['margin']
    target = margin + params['target_gap']
    if target > pilot['discordanceUpper']:
        raise stats.SizingError('target-exceeds-discordance-bound',
                                f'target advantage {target} exceeds the pilot discordance upper bound '
                                f'{pilot["discordanceUpper"]} (REQ-009)')
    common = dict(rule=OD11_OPTION['rule'], test=OD11_OPTION['test'], gamma=OD11_OPTION['gamma'],
                  challengers=params['challengers'], power=params['power'], margin=margin, target=target,
                  discordance_upper=pilot['discordanceUpper'], family_alpha=params['family_alpha'],
                  max_candidates=params['max_candidates'], max_challengers=params['max_challengers'],
                  cost_ratio=pilot['costRatio'])
    rows = []
    for basis, discordance in (('point', pilot['discordance']), ('upper', pilot['discordanceUpper'])):
        n_conf = stats.confirmation_size(discordance=discordance, discordance_upper=pilot['discordanceUpper'],
                                         family_alpha=params['family_alpha'], power=params['power'], margin=margin,
                                         target=target, max_challengers=params['max_challengers'])
        confirmation = _items('c', n_conf)
        for rho in (pilot['rho'], *pilot['rhoInterval']):
            for cap in params['cap']:
                row = {'discordanceBasis': basis, 'discordance': discordance, 'rho': rho, 'cap': cap,
                       'confirmationPrompts': n_conf,
                       'eliminationRepetitions': stats.elimination_repetitions(cost_ratio=pilot['costRatio'], rho=rho)}
                arguments = dict(common, discordance=discordance, rho=rho, cap=cap, confirmation_items=confirmation,
                                 confirmation_sha256=sel.slice_digest(confirmation))
                try:
                    try:
                        config = sel.configure(**arguments, elimination_items=_items('e', 1))
                    except stats.SizingError as error:
                        if error.code != 'elimination-slice-too-small':
                            raise
                        config = sel.configure(**arguments, elimination_items=_items('e', error.needed))
                except stats.SizingError as error:
                    row.update(refused={'code': error.code, 'needed': error.needed})
                else:
                    row.update(confirmationRollouts=config.confirmation_rollouts,
                               eliminationBudget=config.elimination_budget,
                               eliminationPrompts=len(config.elimination_items), refused=None)
                rows.append(row)
    return {'option': OD11_OPTION, 'margin': margin, 'target': target, 'power': params['power'],
            'familyAlpha': params['family_alpha'], 'maxChallengers': params['max_challengers'],
            'challengers': params['challengers'], 'confirmationRepetitions': sel.CONFIRMATION_REPETITIONS,
            'rows': rows}


def _all(args: argparse.Namespace) -> dict:
    pilot = load_pilot(args.pilot)
    parser = build_parser()
    selection = MODES['selection']
    tokens, _ = _params_tokens(parser, ROOT / selection.default_params)
    pilot_sizing(pilot, vars(parser.parse_args(tokens + ['--selection'])))   # refuse before any simulation runs
    rhos = [pilot['rho'], *pilot['rhoInterval']]
    out = {'pilot': pilot,
           'rhoMapping': 'the pilot ICC(1) of per-prompt valid outcomes (shipped arm) is used as the marginal rho; '
                         'its interval ends are run as sensitivity'}
    for name in PILOT_MODES:
        mode = MODES[name]
        path = ROOT / mode.default_params
        tokens, digest = _params_tokens(parser, path)
        sub = parser.parse_args(tokens + [f'--{name}'])
        overrides = {'rho': rhos}
        if name == 'selection':
            overrides['cost_ratio'] = pilot['costRatio']
        if name == 'all-fail':
            overrides['gate_a_record'] = None   # the met rates are cited from this record's gate-a run below
        for key, value in overrides.items():
            setattr(sub, key, value)
        out[name] = {'params': {'path': _display_path(path), 'sha256': digest}, 'seed': sub.seed,
                     'overrides': {k: _display_path(v) if isinstance(v, Path) else v for k, v in overrides.items()},
                     'result': mode.run(sub)}
        if name == 'all-fail':
            out[name]['result']['summary']['od2Implication']['gateA'] = {
                'path': None, 'note': 'gate-a of this record',
                'met': _met_rows(out['gate-a']['result'], sub.strong)}
        if name == 'selection':
            out['sizing'] = pilot_sizing(pilot, vars(sub))
    return out


MODES: dict[str, Mode] = {
    'check': Mode('check the pool model against seeded draws',
                  ('seed', 'replicates', 'prompts', 'classes', 'pass_share'), _check),
    'gate-a': Mode('T004: gate A type I error, coverage and power per OD-1 alpha, independent and clustered',
                   ('seed', 'replicates', 'prompts', 'classes', 'threshold', 'alpha', 'tau', 'alternative',
                    'tolerance', 'null_rho'), _gate_a,
                   default_params='specs/090-lightning-evaluation-v2/evidence/sim-gate-a-params.json'),
    'all-fail': Mode('T005: all-fail bound coverage per OD-2 tau, independent and clustered, and defect detection',
                     ('seed', 'replicates', 'prompts', 'classes', 'alpha', 'tau', 'theta', 'tolerance', 'strong',
                      'defect_rate', 'defect_background'), _all_fail,
                     default_params='specs/090-lightning-evaluation-v2/evidence/sim-all-fail-params.json'),
    'selection': Mode('T006: OD-11 elimination rules and confirmation tests against top-1 of n = 5 independent means',
                      ('seed', 'replicates', 'test_replicates', 'correlation', 'incumbent_share', 'challengers',
                       'margin', 'target_gap', 'epsilon', 'test_margin', 'family_alpha', 'max_challengers',
                       'max_candidates', 'power', 'cost_ratio', 'cap', 'gamma', 'race_alpha', 'race_batch',
                       'baseline_prompts', 'scenario', 'sizing_discordance'), _selection,
                      default_params='specs/090-lightning-evaluation-v2/evidence/sim-selection-params.json'),
    'replay': Mode('T007: decision journals of every OD-11 option on the T006 candidate model, each replayed (REQ-016)',
                   ('seed', 'replicates', 'correlation', 'incumbent_share', 'challengers', 'margin', 'target_gap',
                    'family_alpha', 'max_challengers', 'max_candidates', 'power', 'cost_ratio', 'cap', 'gamma',
                    'race_alpha', 'race_batch', 'scenario'), _replay,
                   default_params='specs/090-lightning-evaluation-v2/evidence/sim-replay-params.json'),
    'gate-b': Mode('SPEC-091 T007: gate B bound coverage and the 2x2 candidate analyses with known effects',
                   ('seed', 'replicates', 'test_replicates', 'correlation', 'classes', 'recall_base', 'effect',
                    'fp_base', 'fp_margin', 'eta', 'gate_b_alpha', 'family_alpha', 'recall_items',
                    'unnecessary_items', 'recall_items_bound', 'r_min', 'f_max', 'bound_recall', 'bound_fp',
                    'tolerance', 'gate_b_scenario'), _gate_b,
                   default_params='specs/091-invocation-gate/evidence/sim-gate-b-params.json'),
    'all': Mode('T019: re-run T004 to T006 with the gate A noise-pilot parameters and size the slices (needs --pilot)',
                ('pilot',), _all,
                default_out='specs/090-lightning-evaluation-v2/evidence/sim-pilot-parameters.json'),
}
ROOT = Path(__file__).resolve().parents[1]


def _unit(text: str) -> float:
    value = float(text)
    if not 0.0 < value < 1.0:
        raise argparse.ArgumentTypeError(f'must be in (0, 1), got {text}')
    return value


def _share(text: str) -> float:
    value = float(text)
    if not 0.0 <= value < 1.0:
        raise argparse.ArgumentTypeError(f'must be in [0, 1), got {text}')
    return value


def _repo_path(text: str) -> Path:
    """A path; a relative one is read from the repository root, so a committed parameters file works anywhere."""
    path = Path(text)
    return path if path.is_absolute() else ROOT / path


def _half_unit(text: str) -> float:
    value = float(text)
    if not 0.0 < value < 0.5:
        raise argparse.ArgumentTypeError(f'must be in (0, 0.5), got {text}')
    return value


def _positive(text: str) -> int:
    value = int(text)
    if value < 1:
        raise argparse.ArgumentTypeError(f'must be a positive integer, got {text}')
    return value


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog='python -m scripts.spec090_simulate', description=__doc__.split('\n')[0])
    modes = parser.add_mutually_exclusive_group(required=True)
    for name, mode in MODES.items():
        modes.add_argument(f'--{name}', dest='mode', action='store_const', const=name, help=mode.help)
    parser.add_argument('--params', type=Path,
                        help='JSON object of option values (e.g. {"seed": 1, "prompts": 100}); options on the '
                             'command line override it')
    parser.add_argument('--out', type=Path, help='write the record here instead of standard output')
    parser.add_argument('--pilot', type=_repo_path, help='T020 noise-pilot report whose sizing input --all uses')
    pool = parser.add_argument_group('pool and draws')
    pool.add_argument('--seed', type=int, help='master seed, recorded (no default)')
    pool.add_argument('--replicates', type=_positive)
    pool.add_argument('--prompts', type=_positive, help='prompts per split (OD-13; no default)')
    pool.add_argument('--classes', type=_positive, help='template classes per split (no default)')
    pool.add_argument('--repetitions', type=_positive, default=3, help='repetitions per prompt (default 3, R3)')
    pool.add_argument('--rho', type=_unit, nargs='+', default=list(OBSERVED_RHO),
                      help='within-prompt correlations (default: the v2 to v4 values)')
    pool.add_argument('--class-share', type=_share, nargs='+', default=list(DEFAULT_CLASS_SHARES),
                      help='shares of Var(p) between classes; 0 is the independent scenario')
    pool.add_argument('--pass-share', type=_unit, help='passing share the pools are matched to (no default)')
    pool.add_argument('--mc-alpha', type=_unit, default=0.01, help='level of the simulation-error intervals')
    gates = parser.add_argument_group('gate options (owner decisions are parameters with no default)')
    gates.add_argument('--threshold', type=_unit, help='gate A passing-share threshold (0.80, SPEC-078 OD-1)')
    gates.add_argument('--alpha', type=_half_unit, nargs='+', help='one-sided levels to simulate (OD-1 options)')
    gates.add_argument('--tau', type=_unit, nargs='+', help='all-fail thresholds to simulate (OD-2 options)')
    gates.add_argument('--alternative', type=_unit, nargs='+', help='passing shares for power')
    gates.add_argument('--tolerance', type=_unit, help='OD-15 tolerance under clustering')
    gates.add_argument('--theta', type=_unit, nargs='+', help='all-fail rates of the coverage grid')
    gates.add_argument('--strong', type=_unit, nargs='+', help='passing shares of strong arms (OD-2 implication)')
    gates.add_argument('--defect-rate', type=_unit, nargs='+', help='rates of a deterministic all-fail defect')
    gates.add_argument('--defect-background', type=_unit, nargs='+',
                       help='passing shares of the arms the defect is added to')
    gates.add_argument('--gate-a-record', type=_repo_path, help='committed T004 record whose met rates are cited')
    gates.add_argument('--null-rho', type=_unit, nargs='+',
                       help='within-prompt correlations of the conjunctive worst-case null pools (low all-fail rate)')
    select = parser.add_argument_group('selection options (T006 and T007; owner decisions are parameters with no default)')
    select.add_argument('--test-replicates', type=_positive, help='replicates of each confirmation-test cell')
    select.add_argument('--correlation', type=_unit_closed, nargs='+',
                        help='cross-candidate latent correlations c of the probit pool')
    select.add_argument('--incumbent-share', type=_unit, help='incumbent majority-pass share')
    select.add_argument('--challengers', type=_positive, help='challengers per selection (at most OD-7)')
    select.add_argument('--margin', type=_share, help='OD-3 margin delta of the end-to-end scenarios')
    select.add_argument('--target-gap', type=_unit, help='OD-3 Delta - delta')
    select.add_argument('--epsilon', type=_unit, help='OD-3 epsilon of "epsilon-good"')
    select.add_argument('--test-margin', type=_share, nargs='+', help='margins of the confirmation-test cells')
    select.add_argument('--family-alpha', type=_unit, help='OD-16 family-wise alpha')
    select.add_argument('--max-challengers', type=_positive, help='OD-7 maximum admitted to confirmation')
    select.add_argument('--max-candidates', type=_positive, help='OD-7 maximum candidates per selection')
    select.add_argument('--power', type=_unit, help='OD-4 power')
    select.add_argument('--cost-ratio', type=float, help='c_p / c_r for r*')
    select.add_argument('--cap', type=_positive, nargs='+', help='session caps in rollouts (OD-4)')
    select.add_argument('--gamma', type=_gamma, nargs='+', help='Berger-Boos gamma values of test (a)')
    select.add_argument('--race-alpha', type=_unit, help='paired racing sign-test level')
    select.add_argument('--race-batch', type=_positive, help='prompts per paired racing round')
    select.add_argument('--baseline-prompts', type=_positive, help='n of the independent-means baseline (5)')
    select.add_argument('--sizing-discordance', type=_unit,
                        help='size confirmation from this discordance instead of each scenario\'s true one')
    select.add_argument('--scenario', choices=SCENARIOS, nargs='+', help='selection scenarios')
    gate = parser.add_argument_group('gate B options (SPEC-091 T007; owner decisions are parameters, no default)')
    gate.add_argument('--recall-base', type=_unit, help='shipped-cell item recall (majority call)')
    gate.add_argument('--effect', type=_unit, help='recall raise of a lever factor\'s cells')
    gate.add_argument('--fp-base', type=_unit, help='item false-positive rate (any call) per cell')
    gate.add_argument('--fp-margin', type=_unit, help='OD-9 false-positive noninferiority margin')
    gate.add_argument('--eta', type=_unit, help='OD-18 interaction equivalence margin')
    gate.add_argument('--gate-b-alpha', type=_half_unit, help='OD-3 alpha of the bounds and the TOST')
    gate.add_argument('--recall-items', type=_positive, nargs='+', help='recall-labelled items per cell (OD-7)')
    gate.add_argument('--unnecessary-items', type=_positive, help='tool-unnecessary items per cell (OD-8)')
    gate.add_argument('--recall-items-bound', type=_positive, help='recall-labelled items of one gate B run')
    gate.add_argument('--r-min', type=_unit, help='OD-3 (ii) recall floor R_min')
    gate.add_argument('--f-max', type=_unit, help='OD-3 (ii) false-positive ceiling F_max')
    gate.add_argument('--bound-recall', type=_unit, nargs='+', help='true recalls of the coverage grid')
    gate.add_argument('--bound-fp', type=_unit, nargs='+', help='true false-positive rates of the coverage grid')
    gate.add_argument('--gate-b-scenario', choices=GATE_B_SCENARIOS, nargs='+', help='2x2 scenarios')
    return parser


def _unit_closed(text: str) -> float:
    value = float(text)
    if not 0.0 < value <= 1.0:
        raise argparse.ArgumentTypeError(f'must be in (0, 1], got {text}')
    return value


def _gamma(text: str) -> float:
    value = float(text)
    if not 0.0 <= value < 0.5:
        raise argparse.ArgumentTypeError(f'must be in [0, 0.5), got {text}')
    return value


def _display_path(path: Path) -> str:
    """Repository-relative when inside the repository, so a committed record does not name one machine."""
    try:
        return path.resolve().relative_to(ROOT).as_posix()
    except ValueError:
        return str(path)


def _code_state() -> dict:
    """The commit the record was produced from, and whether this script or the statistics module differed from it."""
    def git(*cmd):
        try:
            return subprocess.run(['git', *cmd], cwd=ROOT, capture_output=True, text=True, check=True).stdout
        except (OSError, subprocess.CalledProcessError):
            return None
    commit = git('rev-parse', 'HEAD')
    status = git('status', '--porcelain', '--', 'scripts/spec090_simulate.py', 'agent_braid/lightning_stats.py',
                 'agent_braid/lightning_selection.py', 'agent_braid/lightning_gate_b.py')
    return {'commit': commit.strip() if commit else None, 'dirty': None if status is None else bool(status.strip())}


_NOT_PARAMS = frozenset({'mode', 'params', 'out'})


def _params_tokens(parser: argparse.ArgumentParser, path: Path) -> tuple[list[str], str]:
    """Option tokens from a parameters file, and the file's sha256. Unknown keys and mode flags are refused."""
    data = path.read_bytes()
    try:
        values = json.loads(data)
    except ValueError as error:
        parser.error(f'--params {path}: not JSON ({error})')
    if not isinstance(values, dict):
        parser.error(f'--params {path}: expected a JSON object')
    options = {a.dest: a for a in parser._actions if a.option_strings and a.dest not in _NOT_PARAMS | {'help'}}
    tokens: list[str] = []
    for key, value in values.items():
        action = options.get(key)
        if action is None:
            parser.error(f'--params {path}: unknown option {key!r}')
        items = value if isinstance(value, list) and action.nargs == '+' else [value]
        if not items or any(isinstance(v, (bool, dict, list)) or v is None for v in items):
            parser.error(f'--params {path}: invalid value for {key!r}')
        tokens += [action.option_strings[0], *map(str, items)]
    return tokens, 'sha256:' + hashlib.sha256(data).hexdigest()


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    argv = list(sys.argv[1:] if argv is None else argv)
    args = parser.parse_args(argv)
    mode = MODES[args.mode]
    params_path = args.params
    if params_path is None and mode.default_params is not None:
        params_path = ROOT / mode.default_params
    params_digest = None
    if params_path is not None:
        tokens, params_digest = _params_tokens(parser, params_path)
        args = parser.parse_args(tokens + argv)   # command-line options come last, so they win
    missing = [f'--{d.replace("_", "-")}' for d in mode.required if getattr(args, d) is None]
    if missing:
        parser.error(f'--{args.mode} requires {", ".join(missing)}')
    if args.pilot is not None and args.mode != 'all':
        parser.error('--pilot applies to --all only')
    if args.classes is not None and args.prompts is not None and args.classes > args.prompts:
        parser.error('--classes must not exceed --prompts')
    try:
        result = mode.run(args)
    except ValueError as error:
        parser.error(str(error))
    parameters = {k: _display_path(v) if isinstance(v, Path) else v
                  for k, v in sorted(vars(args).items()) if k not in _NOT_PARAMS | {'seed'}}
    record = {'schema': SCHEMA, 'mode': args.mode, 'seed': args.seed, 'python': platform.python_version(),
              'platform': platform.system().lower() + '-' + platform.machine().lower(),
              'code': _code_state(),
              'params': None if params_path is None else {'path': _display_path(params_path), 'sha256': params_digest},
              'parameters': parameters, 'results': {args.mode: result}}
    text = json.dumps(record, indent=2, sort_keys=True) + '\n'
    out = args.out
    if out is None and mode.default_out is not None:
        out = ROOT / mode.default_out
    if out is None:
        sys.stdout.write(text)
    else:
        out.write_text(text)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
