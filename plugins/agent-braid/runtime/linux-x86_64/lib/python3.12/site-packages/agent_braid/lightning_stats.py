# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-090 exact statistics for the Lightning gates (REQ-002, REQ-003, REQ-009, REQ-031).

Exact one-sided Clopper-Pearson bounds found by bisection on binomial tail sums, the all-fail count bound, the exact
sign and McNemar tests, the Holm step-down adjustment, and the plan.md slice-sizing formula. Every level, margin and
power is a parameter: the owner decisions that fix them (OD-1, OD-2, OD-3, OD-4, OD-7, OD-16) stay open here, and no
value of theirs is a default. Exactness holds for the binomial model (independent prompts, repetitions independent
given p); template clustering is simulated elsewhere (REQ-033). Standard library only.
"""
from __future__ import annotations

import math
from fractions import Fraction
from functools import lru_cache
from statistics import NormalDist

_BISECTION_STEPS = 200
_NORMAL = NormalDist()


class SizingError(ValueError):
    """A slice-sizing refusal with a stable ``code``; ``needed`` names the required size when one exists."""

    def __init__(self, code: str, message: str, needed: int | None = None):
        super().__init__(f'{code}: {message}')
        self.code = code
        self.needed = needed


# --- input checks -------------------------------------------------------------------------------------------------


def _count(name: str, value) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f'{name} must be a non-negative integer, got {value!r}')
    return value


def _real(name: str, value) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(f'{name} must be a finite number, got {value!r}')
    return float(value)


def _open_unit(name: str, value: float, upper: float = 1.0) -> float:
    value = _real(name, value)
    if not 0.0 < value < upper:
        raise ValueError(f'{name} must lie in (0, {upper}), got {value!r}')
    return value


def _closed_unit(name: str, value: float) -> float:
    value = _real(name, value)
    if not 0.0 <= value <= 1.0:
        raise ValueError(f'{name} must lie in [0, 1], got {value!r}')
    return value


def _successes(x, n) -> tuple[int, int]:
    x, n = _count('x', x), _count('n', n)
    if n == 0 or x > n:
        raise ValueError(f'need 0 <= x <= n and n >= 1, got x={x}, n={n}')
    return x, n


# --- binomial tails -----------------------------------------------------------------------------------------------


@lru_cache(maxsize=32)
def _log_combs(n: int) -> tuple[float, ...]:
    """log C(n, k) for k = 0..n, each rounded once from the exact integer."""
    logs, c = [], 1
    for k in range(n + 1):
        logs.append(math.log(c))
        c = c * (n - k) // (k + 1)
    return tuple(logs)


def _pmf_terms(n: int, p: float, ks: range):
    log_p, log_q, logs = math.log(p), math.log1p(-p), _log_combs(n)
    for k in ks:
        yield math.exp(logs[k] + k * log_p + (n - k) * log_q)


def _tail_inputs(x, n, p) -> tuple[int, int, float]:
    if isinstance(x, bool) or not isinstance(x, int):
        raise ValueError(f'x must be an integer, got {x!r}')
    return x, _count('n', n), _closed_unit('p', p)


def binom_cdf(x: int, n: int, p: float) -> float:
    """P(X <= x) for X ~ Binomial(n, p)."""
    x, n, p = _tail_inputs(x, n, p)
    if x >= n:
        return 1.0
    if x < 0 or p >= 1.0:
        return 0.0
    if p <= 0.0:
        return 1.0
    return min(1.0, math.fsum(_pmf_terms(n, p, range(x + 1))))


def binom_sf(x: int, n: int, p: float) -> float:
    """P(X >= x) for X ~ Binomial(n, p)."""
    x, n, p = _tail_inputs(x, n, p)
    if x <= 0:
        return 1.0
    if x > n or p <= 0.0:
        return 0.0
    if p >= 1.0:
        return 1.0
    return min(1.0, math.fsum(_pmf_terms(n, p, range(x, n + 1))))


def _bisect(below) -> float:
    """The p in (0, 1) where a continuous monotone tail crosses ``target``; ``below(p)`` is true left of it."""
    lo, hi = 0.0, 1.0
    for _ in range(_BISECTION_STEPS):
        mid = (lo + hi) / 2
        if mid in (lo, hi):
            break
        if below(mid):
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


# --- Clopper-Pearson ----------------------------------------------------------------------------------------------


def clopper_pearson_lower(x: int, n: int, alpha: float) -> float:
    """Exact one-sided lower bound at level ``alpha``: the p with P(X >= x | p) = alpha, 0 when x = 0 (REQ-002)."""
    x, n = _successes(x, n)
    alpha = _open_unit('alpha', alpha, 0.5)
    if x == 0:
        return 0.0
    if x == n:
        return alpha ** (1 / n)
    return _bisect(lambda p: binom_sf(x, n, p) < alpha)  # P(X >= x) increases in p


def clopper_pearson_upper(x: int, n: int, alpha: float) -> float:
    """Exact one-sided upper bound at level ``alpha``: the p with P(X <= x | p) = alpha, 1 when x = n."""
    x, n = _successes(x, n)
    alpha = _open_unit('alpha', alpha, 0.5)
    if x == n:
        return 1.0
    if x == 0:
        return 1 - alpha ** (1 / n)
    return _bisect(lambda p: binom_cdf(x, n, p) > alpha)  # P(X <= x) decreases in p


def all_fail_upper_bound(zero_prompts: int, prompts: int, alpha: float) -> float:
    """Exact upper bound on the all-fail rate theta = E[(1 - p)^3] from the count of 0/3 prompts (REQ-003).

    The caller compares it with the OD-2 threshold tau; this module fixes no tau.
    """
    return clopper_pearson_upper(zero_prompts, prompts, alpha)


# --- paired tests -------------------------------------------------------------------------------------------------


def _half_tail_ge(x: int, n: int) -> Fraction:
    return Fraction(sum(math.comb(n, k) for k in range(x, n + 1)), 2 ** n)


def sign_test(wins: int, losses: int) -> float:
    """Exact one-sided sign test p-value P(X >= wins), X ~ Binomial(wins + losses, 1/2); ties are dropped."""
    wins, losses = _count('wins', wins), _count('losses', losses)
    return float(_half_tail_ge(wins, wins + losses))


def mcnemar_exact(b: int, c: int) -> float:
    """Exact two-sided McNemar p-value on the discordant counts b and c: twice the smaller tail, capped at 1."""
    b, c = _count('b', b), _count('c', c)
    n = b + c
    smaller = min(_half_tail_ge(b, n), _half_tail_ge(c, n))
    return float(min(Fraction(1), 2 * smaller))


# --- Holm ---------------------------------------------------------------------------------------------------------


def holm_adjust(pvalues: list[float]) -> list[float]:
    """Holm step-down adjusted p-values, in the input order."""
    values = [_closed_unit('p-value', value) for value in pvalues]
    m = len(values)
    adjusted = [0.0] * m
    running = 0.0
    for rank, index in enumerate(sorted(range(m), key=lambda i: values[i])):
        running = max(running, min(1.0, (m - rank) * values[index]))
        adjusted[index] = running
    return adjusted


def holm_reject(pvalues: list[float], alpha: float) -> list[bool]:
    """Holm step-down rejections at family-wise level ``alpha`` (the OD-16 alpha), in the input order."""
    alpha = _open_unit('alpha', alpha)
    return [value <= alpha for value in holm_adjust(pvalues)]


# --- slice sizing (plan.md design item 3) -------------------------------------------------------------------------


def _sizing_inputs(discordance, family_alpha, max_challengers, margin, target) -> tuple[float, float]:
    discordance = _closed_unit('discordance', discordance)
    target = _closed_unit('target', target)
    alpha = _open_unit('family_alpha', family_alpha)
    if isinstance(max_challengers, bool) or not isinstance(max_challengers, int) or max_challengers < 1:
        raise ValueError(f'max_challengers must be a positive integer, got {max_challengers!r}')
    margin = _real('margin', margin)
    if margin < 0.0:
        raise ValueError(f'margin must be non-negative, got {margin!r}')
    if target <= margin:
        raise SizingError('target-not-above-margin', f'target advantage {target} must exceed the margin {margin}')
    variance = discordance - target ** 2
    if variance <= 0.0:
        raise SizingError('nonpositive-variance',
                          f'sigma_m^2 = discordance - target^2 = {variance} is not positive')
    return math.sqrt(variance), alpha / max_challengers


def confirmation_power(n: int, *, discordance: float, family_alpha: float, max_challengers: int, margin: float,
                       target: float) -> float:
    """Normal-approximation power of the plan.md test of "advantage <= margin" at true advantage ``target``.

    Power = Phi(sqrt(n) (target - margin) / sigma_m - z_{1 - alpha'}), sigma_m^2 = discordance - target^2 and
    alpha' = family_alpha / max_challengers (the Holm worst case). As in plan.md, sigma_m is used under both the
    null and the alternative.
    """
    n = _count('n', n)
    sigma, alpha_prime = _sizing_inputs(discordance, family_alpha, max_challengers, margin, target)
    return _NORMAL.cdf(math.sqrt(n) * (target - margin) / sigma - _NORMAL.inv_cdf(1 - alpha_prime))


def confirmation_size(*, discordance: float, discordance_upper: float, family_alpha: float, max_challengers: int,
                      power: float, margin: float, target: float) -> int:
    """Confirmation slice size in majority-pass prompts (REQ-009).

    n = ceil(((z_{1 - alpha'} + z_{power}) sigma_m / (target - margin))^2), with sigma_m^2 = discordance - target^2
    from the pilot's point estimate of the discordance and alpha' = family_alpha / max_challengers. Refused when the
    target advantage exceeds ``discordance_upper``, the pilot's exact upper bound on the discordance, because an
    advantage cannot exceed it; a target equal to the bound is sized. The caller chooses the level of that bound;
    ``margin`` and ``target`` are the OD-3 delta and Delta, ``power`` the OD-4 power, which must exceed alpha'.
    """
    discordance_upper = _closed_unit('discordance_upper', discordance_upper)
    target = _closed_unit('target', target)
    if discordance_upper < _closed_unit('discordance', discordance):
        raise ValueError(f'discordance_upper {discordance_upper} is below the point estimate {discordance}')
    power = _open_unit('power', power)
    if target > discordance_upper:
        raise SizingError('target-exceeds-discordance-bound',
                          f'target advantage {target} exceeds the discordance upper bound {discordance_upper}')
    sigma, alpha_prime = _sizing_inputs(discordance, family_alpha, max_challengers, margin, target)
    if power <= alpha_prime:
        raise ValueError(f'power {power} must exceed the per-comparison level {alpha_prime}')
    z = _NORMAL.inv_cdf(1 - alpha_prime) + _NORMAL.inv_cdf(power)
    return math.ceil((z * sigma / (target - margin)) ** 2)


def check_slice(n: int, *, discordance: float, discordance_upper: float, family_alpha: float, max_challengers: int,
                power: float, margin: float, target: float) -> int:
    """Refuse a slice of ``n`` prompts whose power at ``target`` is below ``power``, naming the size (REQ-031).

    Returns the needed size when ``n`` reaches it.
    """
    n = _count('n', n)
    needed = confirmation_size(discordance=discordance, discordance_upper=discordance_upper,
                               family_alpha=family_alpha, max_challengers=max_challengers, power=power,
                               margin=margin, target=target)
    if n < needed:
        raise SizingError('underpowered-slice', f'a slice of {n} prompts is underpowered; {needed} are needed',
                          needed=needed)
    return needed


def elimination_repetitions(*, cost_ratio: float, rho: float) -> int:
    """r* = max(1, round(sqrt(cost_ratio (1 - rho) / rho))) repetitions per elimination prompt (REQ-009).

    ``cost_ratio`` is c_p / c_r and ``rho`` the within-prompt correlation, both measured by the pilot. Halves round
    up.
    """
    cost_ratio = _real('cost_ratio', cost_ratio)
    if cost_ratio <= 0.0:
        raise ValueError(f'cost_ratio must be positive, got {cost_ratio!r}')
    rho = _open_unit('rho', rho)
    return max(1, math.floor(math.sqrt(cost_ratio * (1 - rho) / rho) + 0.5))
