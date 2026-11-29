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
releases) and a sha256 digest of every draw (p, counts, classes and class means).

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
    return Replicate(tuple(probabilities), tuple(draw_counts(probabilities, repetitions, rng)), tuple(class_of),
                     tuple(means))


def draws_digest(replicates: list[Replicate]) -> str:
    payload = json.dumps([[r.probabilities, r.counts, r.class_of, r.class_means] for r in replicates], separators=(',', ':'))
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


MODES: dict[str, Mode] = {
    'check': Mode('check the pool model against seeded draws',
                  ('seed', 'replicates', 'prompts', 'classes', 'pass_share'), _check),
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
    return parser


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
    parameters = {k: v for k, v in sorted(vars(args).items()) if k not in _NOT_PARAMS | {'seed'}}
    record = {'schema': SCHEMA, 'mode': args.mode, 'seed': args.seed, 'python': platform.python_version(),
              'params': None if params_path is None else {'path': str(params_path), 'sha256': params_digest},
              'parameters': parameters, 'results': {args.mode: result}}
    text = json.dumps(record, indent=2, sort_keys=True) + '\n'
    if args.out is None:
        sys.stdout.write(text)
    else:
        args.out.write_text(text)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
