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

Modes are registered in ``MODES``; T004 (``--gate-a``), T005 (``--all-fail``), T006 (``--selection``), SPEC-091
T007 (``--gate-b``) and T019 (``--all --pilot``) add entries and options without changing the pool or draws. Option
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
from pathlib import Path
from statistics import NormalDist
from typing import Callable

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


def _gate_a_met_rates(path: Path, strong: list[float]) -> dict:
    """T004's conjunctive met rates at the strong passing shares, copied from its committed record."""
    data = path.read_bytes()
    record = json.loads(data)
    rows = [{'alpha': a, 'tau': tau, 'rho': c['rho'], 'classShare': c['classShare'], 'passShare': c['target'],
             'met': v['met']}
            for c in record['results']['gate-a']['scenarios']
            if c['truth'] == 'alternative' and c['target'] in strong
            for a, row in c['byAlpha'].items() for tau, v in row['conjunctive'].items()]
    return {'path': _display_path(path), 'sha256': 'sha256:' + hashlib.sha256(data).hexdigest(), 'met': rows}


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
    return parser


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
    status = git('status', '--porcelain', '--', 'scripts/spec090_simulate.py', 'agent_braid/lightning_stats.py')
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
    if args.out is None:
        sys.stdout.write(text)
    else:
        args.out.write_text(text)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
