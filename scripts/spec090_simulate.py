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
  same in both scenarios, so a clustered pool keeps the measured within-prompt correlation.

Then kappa = 1/(lambda*rho) - 1 and s = (1 - lambda*rho)/(rho(1 - lambda)) - 1. Pool quantities (passing share
E[3p^2 - 2p^3], all-fail rate E[(1-p)^3], the between-class correlation of prompt pass outcomes that the OD-15
fallback (b) uses) are exact, from Beta moments. Draws are seeded: each replicate has its own stream, keyed by
seed, scenario label and replicate index, so a replicate is reproducible alone and in any order. A record carries
the seed, the Python version (``random.betavariate`` is stable within a CPython release, not guaranteed across
releases) and a sha256 digest of every draw.

Owner-decision values (OD-1 alpha, OD-2 tau, OD-13 split size, OD-15 tolerance) are parameters with no default.

    python -m scripts.spec090_simulate --check --seed 1 --replicates 500 --prompts 100 --classes 7 --pass-share 0.8

Modes are registered in ``MODES``; T004 (``--gate-a``), T005 (``--all-fail``), T006 (``--selection``), SPEC-091
T007 (``--gate-b``) and T019 (``--all --pilot``) add entries and options without changing the pool or draws.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import platform
import random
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

    def pass_share(self) -> float:
        """E[pi(p)], pi(p) = 3p^2 - 2p^3: the probability that a prompt passes by majority of three repetitions."""
        return 3 * self.moment(2) - 2 * self.moment(3)

    def all_fail_rate(self) -> float:
        """theta = E[(1 - p)^3]: the probability that a prompt is 0/3."""
        return 1 - 3 * self.moment(1) + 3 * self.moment(2) - self.moment(3)

    def within_prompt_icc(self) -> float:
        mu = self.moment(1)
        return (self.moment(2) - mu * mu) / (mu * (1 - mu))

    def class_pass_icc(self) -> float:
        """Correlation of the pass outcomes of two prompts of one class, Var(E[pi | m]) / (P(1 - P))."""
        if self.class_share == 0:
            return 0.0
        s = self.prompt_concentration
        g = [3 * a - 2 * b for a, b in zip(_conditional_poly(2, s) + [0.0], _conditional_poly(3, s))]
        g2 = [0.0] * (2 * len(g) - 1)
        for i, a in enumerate(g):
            for j, b in enumerate(g):
                g2[i + j] += a * b
        moments = self._class_moments(len(g2) - 1)
        eg = math.fsum(c * m for c, m in zip(g, moments))
        eg2 = math.fsum(c * m for c, m in zip(g2, moments))
        return (eg2 - eg * eg) / (eg * (1 - eg))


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


def pool_for_pass_share(target: float, *, rho: float, class_share: float = 0.0) -> Pool:
    """The pool with the given rho and class share whose passing share equals ``target`` (e.g. a gate boundary)."""
    return _pool_for(target, rho, class_share, Pool.pass_share, increasing=True)


def pool_for_all_fail_rate(target: float, *, rho: float, class_share: float = 0.0) -> Pool:
    """The pool with the given rho and class share whose all-fail rate theta equals ``target``."""
    return _pool_for(target, rho, class_share, Pool.all_fail_rate, increasing=False)


# --- seeded draws -------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Replicate:
    counts: tuple[int, ...]        # valid repetitions per prompt
    class_of: tuple[int, ...]      # class index per prompt
    class_means: tuple[float, ...]  # latent class mean m per class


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
                   repetitions: int = 3) -> Replicate:
    """One seeded replicate of a split: ``prompts`` prompts in ``classes`` classes, ``repetitions`` each (3, R3)."""
    rng = replicate_rng(seed, label, index)
    probabilities, class_of, means = draw_probabilities(pool, prompts, classes, rng)
    return Replicate(tuple(draw_counts(probabilities, repetitions, rng)), tuple(class_of), tuple(means))


def draws_digest(replicates: list[Replicate]) -> str:
    payload = json.dumps([[r.counts, r.class_of, r.class_means] for r in replicates], separators=(',', ':'))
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
    mean = math.fsum(values) / r
    sd = math.sqrt(math.fsum((v - mean) ** 2 for v in values) / (r - 1)) if r > 1 else 0.0
    half = NormalDist().inv_cdf(1 - alpha / 2) * sd / math.sqrt(r)
    return mean, [mean - half, mean + half]


# --- modes --------------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Mode:
    help: str
    required: tuple[str, ...]           # option destinations the mode needs; refused when missing
    run: Callable[[argparse.Namespace], dict]


def _check(args: argparse.Namespace) -> dict:
    """Calibration check: exact pool quantities against seeded draws, per rho and class share."""
    scenarios = []
    for rho in args.rho:
        for share in args.class_share:
            pool = pool_for_pass_share(args.pass_share, rho=rho, class_share=share)
            label = f'check/rho={rho!r}/share={share!r}'
            reps = [draw_replicate(pool, seed=args.seed, label=label, index=i, prompts=args.prompts,
                                   classes=args.classes, repetitions=args.repetitions)
                    for i in range(args.replicates)]
            k = args.repetitions
            passing = [sum(1 for c in r.counts if majority_pass(c, k)) / args.prompts for r in reps]
            zero = [sum(1 for c in r.counts if c == 0) / args.prompts for r in reps]
            iccs = [x for x in (anova_icc(list(r.counts), k) for r in reps) if x is not None] if k > 1 else []
            pass_mean, pass_ci = _mean_interval(passing, args.mc_alpha)
            zero_mean, zero_ci = _mean_interval(zero, args.mc_alpha)
            scenarios.append({
                'label': label,
                'exact': {'mean': pool.mean, 'rho': pool.rho, 'classShare': pool.class_share,
                          'betweenClassVariance': pool.between_class_variance, 'passShare': pool.pass_share(),
                          'allFailRate': pool.all_fail_rate(), 'withinPromptIcc': pool.within_prompt_icc(),
                          'classPassIcc': pool.class_pass_icc()},
                'simulated': {'passShare': pass_mean, 'passShareInterval': pass_ci, 'allFailRate': zero_mean,
                              'allFailInterval': zero_ci,
                              'meanAnovaIcc': math.fsum(iccs) / len(iccs) if iccs else None},
                'drawsDigest': draws_digest(reps),
            })
    return {'scenarios': scenarios}


MODES: dict[str, Mode] = {
    'check': Mode('check the pool model against seeded draws',
                  ('replicates', 'prompts', 'classes', 'pass_share'), _check),
}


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
    parser.add_argument('--seed', type=int, required=True, help='master seed, recorded')
    parser.add_argument('--out', type=Path, help='write the record here instead of standard output')
    pool = parser.add_argument_group('pool and draws')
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
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    mode = MODES[args.mode]
    missing = [f'--{d.replace("_", "-")}' for d in mode.required if getattr(args, d) is None]
    if missing:
        parser.error(f'--{args.mode} requires {", ".join(missing)}')
    if args.classes is not None and args.prompts is not None and args.classes > args.prompts:
        parser.error('--classes must not exceed --prompts')
    record = {'schema': SCHEMA, 'mode': args.mode, 'seed': args.seed, 'python': platform.python_version(),
              'parameters': {k: v for k, v in sorted(vars(args).items()) if k not in ('mode', 'out', 'seed')},
              **mode.run(args)}
    text = json.dumps(record, indent=2, sort_keys=True) + '\n'
    if args.out is None:
        sys.stdout.write(text)
    else:
        args.out.write_text(text)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
