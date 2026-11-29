# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-090 paired, synchronized selection (T006, T007, T011, T014; REQ-008 to REQ-012, REQ-016, REQ-019, REQ-027,
REQ-031, REQ-034 to REQ-036, REQ-041).

A selection compares challengers with an incumbent in two stages on two frozen, disjoint slices of prompts:

1. **Elimination** (a screen with no power target). Rounds are synchronized: every surviving challenger and the
   incumbent receive the same new elimination prompts, ``r*`` repetitions each, and challengers are ranked by the sum
   of their per-prompt valid-count differences against the incumbent (the paired valid-rate difference, averaged over
   repetitions, times a constant common to every survivor). The rule is one of the OD-11 options: synchronized
   successive halving (``halving``), synchronized successive rejects (``sysr``) or paired racing (``racing``). Rounds
   stop when one challenger survives or the elimination budget is spent; at most the OD-7 maximum go on.
2. **Confirmation** (the replacement test, REQ-011). Each finalist and the incumbent run every confirmation prompt 3
   times; per prompt the majority-pass difference D (challenger minus incumbent) is -1, 0 or 1. The test of OD-11
   rejects "advantage E[D] <= margin": (a) exact unconditional, (b) sign-flip permutation, (c) exact conditional
   McNemar (margin 0 only). Holm over the finalists at the OD-16 family-wise alpha (REQ-035). The incumbent is kept
   unless a finalist's test rejects; the elimination results never reach the test.

Every owner decision (OD-3 margin and target, OD-4 power and cap, OD-7 maxima, OD-11 rule and test, OD-16 alpha) is
a parameter with no default. Sizing reuses ``lightning_stats``. Scoring is injected: ``evaluate(arms, items,
repetitions)`` returns, for every arm and item id, the list of repetition outcomes (True for a valid first attempt).
This module spends no rollout. Standard library only.
"""
from __future__ import annotations

import hashlib
import inspect
import json
import math
import re
from dataclasses import dataclass
from fractions import Fraction
from functools import lru_cache
from typing import Callable, Mapping, Sequence

from agent_braid import lightning_stats as stats
from agent_braid.lightning_heldout_v2 import normalize_words

RULES = ('halving', 'sysr', 'racing')
TESTS = ('a', 'b', 'c')
CONFIRMATION_REPETITIONS = 3
Q_GRID = 100   # test (a): the nuisance discordance is scanned on i / Q_GRID plus the exact confidence-set endpoints
Q_FINE_FROM, Q_FINE = 0.9, 2000   # and on j / Q_FINE above Q_FINE_FROM, where an interior supremum lies (see below)
_Q_POINTS = tuple(sorted({i / Q_GRID for i in range(Q_GRID + 1)}
                         | {j / Q_FINE for j in range(int(Q_FINE_FROM * Q_FINE), Q_FINE + 1)}))

Evaluate = Callable[[Sequence[str], Sequence['Item'], int], Mapping[str, Mapping[str, Sequence[bool]]]]


class SelectionError(ValueError):
    """A selection refusal with a stable ``code``."""

    def __init__(self, code: str, message: str):
        super().__init__(f'{code}: {message}')
        self.code = code


@dataclass(frozen=True)
class Item:
    """One prompt of a slice: its identifier, text and the content fingerprint recorded when it was frozen."""

    id: str
    text: str
    fingerprint: str


def normalized_text(text: str) -> str:
    """The SPEC-078 word normalization (lower case, words only), as the leakage checks use it."""
    return ' '.join(normalize_words(text))


def slice_digest(items: Sequence[Item]) -> str:
    """sha256 of a slice in order: identifier, fingerprint and exact text of every item (REQ-034 freeze). The
    normalized text serves the disjointness checks only, so an edit that normalizes away still changes the digest."""
    payload = json.dumps([[i.id, i.fingerprint, i.text] for i in items], separators=(',', ':'), ensure_ascii=False)
    return 'sha256:' + hashlib.sha256(payload.encode()).hexdigest()


# --- input checks -------------------------------------------------------------------------------------------------


def _positive_int(name: str, value) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise ValueError(f'{name} must be a positive integer, got {value!r}')
    return value


def _unit(name: str, value) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0.0 < value < 1.0:
        raise ValueError(f'{name} must lie in (0, 1), got {value!r}')
    return float(value)


def _check_slices(elimination: Sequence[Item], confirmation: Sequence[Item]) -> None:
    for name, items in (('elimination', elimination), ('confirmation', confirmation)):
        if not items:
            raise SelectionError('empty-slice', f'the {name} slice is empty')
        for item in items:
            if not isinstance(item, Item):
                raise ValueError(f'{name} slice items must be Item, got {item!r}')
        for key in ('id', 'fingerprint', 'text'):
            values = [normalized_text(i.text) if key == 'text' else getattr(i, key) for i in items]
            if len(set(values)) != len(values):
                raise SelectionError('duplicate-item', f'the {name} slice repeats an item {key}')
    # REQ-034: disjoint by prompt, fingerprint and normalized text.
    for key in ('id', 'fingerprint', 'text'):
        def values(items):
            return {normalized_text(i.text) if key == 'text' else getattr(i, key) for i in items}
        shared = values(elimination) & values(confirmation)
        if shared:
            raise SelectionError('slices-not-disjoint', f'the confirmation slice shares {len(shared)} item '
                                                        f'{key}(s) with the elimination slice')


# --- elimination plans --------------------------------------------------------------------------------------------


def _halving_survivors(challengers: int) -> list[int]:
    sizes = [challengers]
    while sizes[-1] > 1:
        sizes.append(math.ceil(sizes[-1] / 2))
    return sizes[:-1]   # survivors at the start of each round


def _halving_plan(challengers: int, budget: int, repetitions: int) -> list[int]:
    """Prompts per round: the budget split equally over ceil(log2 K) rounds, each paying for all its arms."""
    sizes = _halving_survivors(challengers)
    if not sizes:
        return []
    share = budget // len(sizes)
    return [share // (repetitions * (s + 1)) for s in sizes]


def _sysr_schedule(challengers: int, scale: int) -> list[int]:
    """Successive-rejects cumulative prompts per survivor, n_k = ceil((N - K) / (logbar(K) (K + 1 - k)))."""
    k = challengers
    logbar = 0.5 + math.fsum(1 / i for i in range(2, k + 1))
    return [max(0, math.ceil((scale - k) / (logbar * (k + 1 - phase)))) for phase in range(1, k)]


def _sysr_cost(challengers: int, scale: int, repetitions: int) -> int:
    cost, previous = 0, 0
    for phase, cumulative in enumerate(_sysr_schedule(challengers, scale), start=1):
        cost += (cumulative - previous) * repetitions * (challengers - phase + 2)
        previous = cumulative
    return cost


def _sysr_plan(challengers: int, budget: int, repetitions: int) -> list[int]:
    """New prompts per phase at the largest scale N whose cost fits the budget (Audibert-Bubeck schedule)."""
    if challengers < 2:
        return []
    lo, hi = challengers, challengers + budget + 1   # cost(N) >= N - K, so hi does not fit
    while hi - lo > 1:
        mid = (lo + hi) // 2
        if _sysr_cost(challengers, mid, repetitions) <= budget:
            lo = mid
        else:
            hi = mid
    schedule = _sysr_schedule(challengers, lo)
    return [b - a for a, b in zip([0] + schedule[:-1], schedule)]


def elimination_plan(rule: str, challengers: int, budget: int, repetitions: int) -> list[int] | None:
    """Prompts per round for the deterministic rules; ``None`` for racing, whose rounds depend on the outcomes."""
    if rule == 'halving':
        return _halving_plan(challengers, budget, repetitions)
    if rule == 'sysr':
        return _sysr_plan(challengers, budget, repetitions)
    if rule == 'racing':
        return None
    raise SelectionError('unknown-rule', f'elimination rule must be one of {RULES}, got {rule!r}')


def _plan_runs(rule: str, challengers: int, budget: int, repetitions: int,
               race_batch: int | None = None) -> bool:
    """Whether the budget lets the rule run on data: every halving round and every sysr phase gets at least one new
    prompt (no drop is made on ties alone), and racing affords one full batch with every arm."""
    if challengers < 2:
        return True
    if rule == 'racing':
        return budget >= repetitions * (challengers + 1) * race_batch
    return all(elimination_plan(rule, challengers, budget, repetitions))


def minimum_elimination_budget(rule: str, challengers: int, repetitions: int,
                               race_batch: int | None = None) -> int:
    """The smallest elimination budget (rollouts) with which the rule runs. A linear scan: with the ceilings of the
    successive-rejects schedule, whether sysr runs is not monotone in the budget."""
    budget = 0
    while not _plan_runs(rule, challengers, budget, repetitions, race_batch):
        budget += 1
    return budget


def elimination_capacity(rule: str, challengers: int, budget: int, repetitions: int) -> int:
    """The most elimination prompts the rule can consume; the elimination slice must hold at least this many."""
    if challengers < 2:
        return 0
    if rule == 'racing':
        return budget // (repetitions * 3)   # racing stops at one survivor, so a round has at least 3 arms
    return sum(elimination_plan(rule, challengers, budget, repetitions))


# --- configuration ------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class SelectionConfig:
    rule: str
    test: str
    challengers: int
    margin: float
    target: float
    family_alpha: float
    max_challengers: int
    elimination_repetitions: int
    elimination_items: tuple[Item, ...]
    confirmation_items: tuple[Item, ...]
    confirmation_digest: str
    confirmation_size: int        # the sized minimum (REQ-009); the frozen slice may be longer
    confirmation_rollouts: int    # reserved for the OD-7 maximum of finalists plus the incumbent
    elimination_budget: int       # the cap left after confirmation (REQ-009, REQ-041)
    gamma: float | None = None    # test (a): Berger-Boos confidence level for the nuisance discordance
    race_alpha: float | None = None
    race_batch: int | None = None


def configure(*, rule: str, test: str, challengers: int, elimination_items: Sequence[Item],
              confirmation_items: Sequence[Item], confirmation_sha256: str, discordance: float,
              discordance_upper: float, family_alpha: float, power: float, margin: float, target: float,
              max_candidates: int, max_challengers: int, cost_ratio: float, rho: float, cap: int,
              gamma: float | None = None, race_alpha: float | None = None,
              race_batch: int | None = None, audit_guard: Sequence[str] | None = None) -> SelectionConfig:
    """Validate a selection before any rollout and size it (REQ-009, REQ-031, REQ-034, REQ-041).

    ``discordance`` and ``discordance_upper`` are the gate A noise pilot's point estimate and exact upper bound of the
    majority-pass discordance; ``margin`` and ``target`` the OD-3 delta and Delta; ``power`` and ``cap`` (rollouts)
    OD-4; ``max_candidates`` and ``max_challengers`` OD-7; ``family_alpha`` OD-16; ``cost_ratio`` (c_p / c_r) and
    ``rho`` the pilot's cost ratio and within-prompt correlation. ``confirmation_sha256`` is the digest the
    confirmation slice was frozen under before elimination. Refusals carry a code; sizing refusals are
    ``lightning_stats.SizingError`` and name the needed size. There is no fallback: a refused configuration is
    resolved by the owner (a smaller pool, a larger Delta or no selection, OD-4). ``audit_guard`` (``AuditSet.guard``)
    refuses any slice item that is an audit item (REQ-027); an audit report among the arguments is refused (REQ-036).
    """
    _refuse_audit_reports(dict(locals()))
    if rule not in RULES:
        raise SelectionError('unknown-rule', f'elimination rule must be one of {RULES}, got {rule!r}')
    if test not in TESTS:
        raise SelectionError('unknown-test', f'confirmation test must be one of {TESTS}, got {test!r}')
    challengers = _positive_int('challengers', challengers)
    max_candidates = _positive_int('max_candidates', max_candidates)
    max_challengers = _positive_int('max_challengers', max_challengers)
    cap = _positive_int('cap', cap)
    if challengers > max_candidates:
        raise SelectionError('too-many-candidates', f'{challengers} candidates exceed the maximum {max_candidates}')
    family_alpha = _unit('family_alpha', family_alpha)
    alpha_prime = family_alpha / max_challengers
    if test == 'a':
        if isinstance(gamma, bool) or not isinstance(gamma, (int, float)) or not 0.0 <= gamma < alpha_prime:
            raise SelectionError('gamma-required',
                                 f'test (a) needs a Berger-Boos gamma in [0, {alpha_prime}), got {gamma!r}')
        gamma = float(gamma)
    elif gamma is not None:
        raise SelectionError('gamma-unused', f'gamma applies to test (a) only, got test {test!r}')
    if test == 'c' and margin != 0:
        raise SelectionError('mcnemar-needs-zero-margin', f'test (c) is exact only at margin 0, got {margin!r}')
    if rule == 'racing':
        race_alpha = _unit('race_alpha', race_alpha)
        race_batch = _positive_int('race_batch', race_batch)
    elif race_alpha is not None or race_batch is not None:
        raise SelectionError('racing-options-unused', f'race_alpha and race_batch apply to racing only, not {rule!r}')
    elimination_items, confirmation_items = tuple(elimination_items), tuple(confirmation_items)
    _check_slices(elimination_items, confirmation_items)
    if audit_guard is not None:
        _check_audit_guard(audit_guard, (elimination_items, confirmation_items))
    digest = slice_digest(confirmation_items)
    if confirmation_sha256 != digest:
        raise SelectionError('confirmation-not-frozen',
                             f'the confirmation slice digest {digest} differs from the frozen {confirmation_sha256!r}')
    needed = stats.check_slice(len(confirmation_items), discordance=discordance, discordance_upper=discordance_upper,
                               family_alpha=family_alpha, max_challengers=max_challengers, power=power,
                               margin=margin, target=target)
    repetitions = stats.elimination_repetitions(cost_ratio=cost_ratio, rho=rho)
    confirmation_rollouts = (max_challengers + 1) * len(confirmation_items) * CONFIRMATION_REPETITIONS
    if cap < confirmation_rollouts:
        raise stats.SizingError('cap-below-confirmation-slice',
                                f'a cap of {cap} rollouts cannot hold the confirmation slice of '
                                f'{len(confirmation_items)} '
                                f'prompts (sized minimum {needed}) for {max_challengers} finalists and the incumbent; '
                                f'{confirmation_rollouts} rollouts are needed', needed=confirmation_rollouts)
    budget = cap - confirmation_rollouts
    if not _plan_runs(rule, challengers, budget, repetitions, race_batch):
        minimum = confirmation_rollouts + minimum_elimination_budget(rule, challengers, repetitions,
                                                                     race_batch)
        raise stats.SizingError('cap-leaves-no-elimination',
                                f'{budget} rollouts left after confirmation cannot run {rule} over {challengers} '
                                f'candidates at {repetitions} repetitions; a cap of {minimum} is needed',
                                needed=minimum)
    capacity = elimination_capacity(rule, challengers, budget, repetitions)
    if len(elimination_items) < capacity:
        raise stats.SizingError('elimination-slice-too-small',
                                f'the budget can consume {capacity} elimination prompts; the slice has '
                                f'{len(elimination_items)}', needed=capacity)
    return SelectionConfig(rule=rule, test=test, challengers=challengers, margin=float(margin), target=float(target),
                           family_alpha=family_alpha, max_challengers=max_challengers,
                           elimination_repetitions=repetitions, elimination_items=elimination_items,
                           confirmation_items=confirmation_items, confirmation_digest=digest,
                           confirmation_size=needed, confirmation_rollouts=confirmation_rollouts,
                           elimination_budget=budget, gamma=gamma, race_alpha=race_alpha, race_batch=race_batch)


# --- scoring ------------------------------------------------------------------------------------------------------


def _valid_counts(evaluate: Evaluate, arms: list[str], items: Sequence[Item], repetitions: int
                  ) -> dict[str, list[int]]:
    """Valid repetitions per arm and item, from one call: every arm sees the same items and repetitions (SC-011)."""
    if not items:
        return {arm: [] for arm in arms}
    return _counts(evaluate(tuple(arms), tuple(items), repetitions), arms, items, repetitions)


def _counts(result, arms: Sequence[str], items: Sequence[Item], repetitions: int) -> dict[str, list[int]]:
    """Check one evaluation result's shape and count the valid repetitions per arm and item."""
    counts = {}
    for arm in arms:
        row = result.get(arm) if isinstance(result, Mapping) else None
        if not isinstance(row, Mapping):
            raise SelectionError('evaluation-shape', f'no outcomes for arm {arm!r}')
        out = []
        for item in items:
            reps = row.get(item.id)
            if (not isinstance(reps, (list, tuple)) or len(reps) != repetitions
                    or any(not isinstance(r, bool) for r in reps)):
                raise SelectionError('evaluation-shape',
                                     f'arm {arm!r} item {item.id!r} needs {repetitions} boolean outcomes')
            out.append(sum(reps))
        counts[arm] = out
    return counts


def _check_arms(incumbent: str | None, challengers: Sequence[str]) -> list[str]:
    challengers = list(challengers)
    names = ([] if incumbent is None else [incumbent]) + challengers
    if any(not isinstance(n, str) or not n for n in names) or len(set(names)) != len(names):
        raise SelectionError('arm-names', 'arm names must be distinct non-empty strings')
    return challengers


# --- elimination --------------------------------------------------------------------------------------------------


def eliminate(config: SelectionConfig, incumbent: str | None, challengers: Sequence[str], evaluate: Evaluate) -> dict:
    """Synchronized elimination (REQ-008, REQ-010, REQ-041). Returns the rounds, the finalists and the rollouts.

    ``incumbent`` None runs the elimination among ``challengers`` alone (an optimizer round, which has no incumbent
    to test against): every arm still sees the same items, so ranking by each arm's own valid count is ranking by its
    paired difference against any common arm.
    """
    challengers = _check_arms(incumbent, challengers)
    if len(challengers) != config.challengers:
        raise SelectionError('candidate-count', f'configured for {config.challengers} challengers, got '
                                                f'{len(challengers)}')
    order = {c: i for i, c in enumerate(challengers)}
    reps = config.elimination_repetitions
    plan = elimination_plan(config.rule, len(challengers), config.elimination_budget, reps)
    survivors, totals = list(challengers), {c: 0 for c in challengers}
    reference = [] if incumbent is None else [incumbent]
    history: dict[str, list[int]] = {arm: [] for arm in reference + challengers}
    rounds, cursor, spent, stop, seen = [], 0, 0, 'one-survivor', 0

    def ranked(arms):
        return sorted(arms, key=lambda c: (-totals[c], order[c]))

    while len(survivors) > 1:
        arms = reference + survivors
        if plan is not None:
            if len(rounds) == len(plan):
                stop = 'budget-spent'
                break
            count = plan[len(rounds)]
        else:
            # Bounded by the slice too: without a reference arm (an optimizer round) the budget affords more prompts
            # than the capacity the slice was sized for.
            count = min(config.race_batch, (config.elimination_budget - spent) // (reps * len(arms)),
                        len(config.elimination_items) - cursor)
            if count == 0:
                stop = 'slice-exhausted' if cursor >= len(config.elimination_items) else 'budget-spent'
                break
        items = config.elimination_items[cursor:cursor + count]
        if len(items) < count:
            raise SelectionError('elimination-slice-exhausted',
                                 f'round {len(rounds) + 1} needs {count} new prompts; {len(items)} remain')
        cursor += count
        counts = _valid_counts(evaluate, arms, items, reps)
        spent += len(arms) * len(items) * reps
        for arm in arms:
            history[arm] += counts[arm]
        for c in survivors:
            totals[c] += sum(counts[c]) - (sum(counts[incumbent]) if incumbent is not None else 0)
        seen += len(items)
        before = list(survivors)
        if config.rule == 'halving':
            survivors = ranked(survivors)[:math.ceil(len(survivors) / 2)]
        elif config.rule == 'sysr':
            survivors = ranked(survivors)[:-1]
        else:
            leader = ranked(survivors)[0]
            kept = [leader]
            for c in survivors:
                if c == leader:
                    continue
                wins = sum(1 for a, b in zip(history[leader], history[c]) if a > b)
                losses = sum(1 for a, b in zip(history[leader], history[c]) if a < b)
                if stats.sign_test(wins, losses) > config.race_alpha:
                    kept.append(c)
            survivors = ranked(kept)
        rounds.append({'items': [i.id for i in items], 'arms': arms,
                       'meanDifference': {c: (totals[c] / (reps * seen) if seen else 0.0) for c in before},
                       'dropped': [c for c in before if c not in survivors]})
    finalists = ranked(survivors)[:config.max_challengers]
    return {'rounds': rounds, 'finalists': finalists, 'stop': stop if len(survivors) > 1 else 'one-survivor',
            'rollouts': spent, 'prompts': cursor}


# --- confirmation tests -------------------------------------------------------------------------------------------


@lru_cache(maxsize=8192)
def _difference_tail(n: int, p_plus: float, p_minus: float) -> tuple[float, ...]:
    """P(T >= t) for t = -n..n (index t + n), T = wins - losses over n prompts with P(D = 1) = p_plus and
    P(D = -1) = p_minus. Repeated convolution with additions and multiplications only, so it is reproducible."""
    p_zero = 1.0 - p_plus - p_minus
    dist = [1.0]
    for _ in range(n):
        padded = dist + [0.0, 0.0]
        dist = [p_minus * a + p_zero * b + p_plus * c
                for a, b, c in zip(padded, [0.0] + padded[:-1], [0.0, 0.0] + padded[:-2])]
    tail, acc = [0.0] * (2 * n + 1), 0.0
    for i in range(2 * n, -1, -1):
        acc += dist[i]
        tail[i] = min(1.0, acc)
    return tuple(tail)


def _null_tail(n: int, margin: float, q: float, t: int) -> float:
    """P(T >= t) at discordance q on the least favourable null point: advantage min(margin, q)."""
    a = min(margin, q)
    return _difference_tail(n, (q + a) / 2, max(0.0, (q - a) / 2))[t + n]


def _paired_counts(wins, losses, prompts) -> tuple[int, int, int]:
    for name, value in (('wins', wins), ('losses', losses), ('prompts', prompts)):
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise ValueError(f'{name} must be a non-negative integer, got {value!r}')
    if prompts < 1 or wins + losses > prompts:
        raise ValueError(f'need wins + losses <= prompts and prompts >= 1, got {wins}, {losses}, {prompts}')
    return wins, losses, prompts


def _margin(margin) -> float:
    if isinstance(margin, bool) or not isinstance(margin, (int, float)) or not 0.0 <= margin < 1.0:
        raise ValueError(f'margin must lie in [0, 1), got {margin!r}')
    return float(margin)


@lru_cache(maxsize=65536)
def unconditional_pvalue(wins: int, losses: int, prompts: int, margin: float, gamma: float) -> float:
    """Test (a): one-sided exact unconditional test of "advantage <= margin" (Berger-Boos style).

    T = wins - losses. For a fixed discordance q, P(T >= t) increases with the advantage, so the null supremum is at
    advantage min(margin, q); the p-value maximizes that over q in the exact two-sided 1 - gamma Clopper-Pearson
    interval for q (the discordant count is Binomial(prompts, q) whatever the advantage) and adds gamma. gamma = 0
    maximizes over all of [0, 1]. The maximum is taken over the grid i / Q_GRID inside the interval and the interval's
    two endpoints, plus j / Q_FINE above Q_FINE_FROM. Above the null mean the tail grows with q, so the supremum is
    at the upper endpoint, except near q = 1, where T loses its ties and takes only the parity of ``prompts``: for t of
    the other parity the supremum is interior, close to 1 (about q = 0.9945 at 252 prompts), which the fine points
    cover. Elsewhere the p-value is exact to the grid resolution.
    """
    wins, losses, prompts = _paired_counts(wins, losses, prompts)
    margin = _margin(margin)
    if isinstance(gamma, bool) or not isinstance(gamma, (int, float)) or not 0.0 <= gamma < 0.5:
        raise ValueError(f'gamma must lie in [0, 0.5), got {gamma!r}')
    discordant, t = wins + losses, wins - losses
    if gamma == 0:
        lo, hi = 0.0, 1.0
    else:
        lo = stats.clopper_pearson_lower(discordant, prompts, gamma / 2) if discordant else 0.0
        hi = stats.clopper_pearson_upper(discordant, prompts, gamma / 2)
    qs = {lo, hi} | {q for q in _Q_POINTS if lo <= q <= hi}
    return min(1.0, gamma + max(_null_tail(prompts, margin, q, t) for q in qs))


@lru_cache(maxsize=65536)
def sign_flip_pvalue(wins: int, losses: int, prompts: int, margin: float) -> float:
    """Test (b): exact sign-flip permutation p-value of S = sum of (D_i - margin), one-sided.

    Every sign pattern of the |D_i - margin| values is equally likely, which is the null only when the differences
    are symmetric about the margin: exact at margin 0, approximate for a positive margin (its size is simulated).
    Counted in exact rational arithmetic.
    """
    wins, losses, prompts = _paired_counts(wins, losses, prompts)
    d = Fraction(_margin(margin))
    ties = prompts - wins - losses
    observed = -d * ties + (1 - d) * wins - (1 + d) * losses
    tie_tail = [0] * (ties + 2)    # tie_tail[k] = sum_{j >= k} C(ties, j)
    for k in range(ties, -1, -1):
        tie_tail[k] = tie_tail[k + 1] + math.comb(ties, k)
    total = 0
    for k1 in range(wins + 1):
        for k2 in range(losses + 1):
            rest = (1 - d) * (2 * k1 - wins) + (1 + d) * (2 * k2 - losses)
            if d == 0:
                count = 2 ** ties if rest >= observed else 0
            else:   # need d (2 k0 - ties) >= observed - rest
                k0 = math.ceil(((observed - rest) / d + ties) / 2)
                count = tie_tail[min(max(k0, 0), ties + 1)]
            total += math.comb(wins, k1) * math.comb(losses, k2) * count
    return float(Fraction(total, 2 ** prompts))


def confirmation_pvalue(test: str, *, wins: int, losses: int, prompts: int, margin: float,
                        gamma: float | None = None) -> float:
    """One-sided p-value of "advantage <= margin" under the OD-11 test ``test``."""
    if test == 'a':
        if gamma is None:
            raise SelectionError('gamma-required', 'test (a) needs gamma')
        return unconditional_pvalue(wins, losses, prompts, float(margin), float(gamma))
    if test == 'b':
        return sign_flip_pvalue(wins, losses, prompts, float(margin))
    if test == 'c':
        if margin != 0:
            raise SelectionError('mcnemar-needs-zero-margin', f'test (c) is exact only at margin 0, got {margin!r}')
        _paired_counts(wins, losses, prompts)
        return stats.sign_test(wins, losses)   # one-sided exact conditional McNemar
    raise SelectionError('unknown-test', f'confirmation test must be one of {TESTS}, got {test!r}')


def replacement_decision(config: SelectionConfig, paired: Mapping[str, tuple[int, int]], order: Sequence[str]) -> dict:
    """The replacement decision from each finalist's confirmation (wins, losses) against the incumbent.

    Holm over the finalists at the family-wise alpha (REQ-035); the replacing finalist, if any, is the rejected one
    with the largest confirmation advantage, then the earlier in ``order``.
    """
    n = len(config.confirmation_items)
    pvalues = [confirmation_pvalue(config.test, wins=paired[f][0], losses=paired[f][1], prompts=n,
                                   margin=config.margin, gamma=config.gamma) for f in order]
    rejected = stats.holm_reject(pvalues, config.family_alpha) if pvalues else []
    tests = [{'arm': f, 'wins': paired[f][0], 'losses': paired[f][1],
              'advantage': (paired[f][0] - paired[f][1]) / n, 'pvalue': p, 'rejected': r}
             for f, p, r in zip(order, pvalues, rejected)]
    accepted = [t for t in tests if t['rejected']]
    winner = max(accepted, key=lambda t: t['wins'] - t['losses'])['arm'] if accepted else None
    return {'tests': tests, 'winner': winner}


def confirm(config: SelectionConfig, incumbent: str, finalists: Sequence[str], evaluate: Evaluate) -> dict:
    """The replacement test on the confirmation slice (REQ-011, REQ-034, REQ-035), on per-prompt majority pass."""
    if not isinstance(incumbent, str):
        raise SelectionError('arm-names', 'the replacement test needs an incumbent')
    finalists = _check_arms(incumbent, finalists)
    if len(finalists) > config.max_challengers:
        raise SelectionError('too-many-finalists', f'{len(finalists)} finalists exceed {config.max_challengers}')
    if slice_digest(config.confirmation_items) != config.confirmation_digest:
        raise SelectionError('confirmation-not-frozen', 'the confirmation slice changed after configuration')
    arms = [incumbent] + finalists
    counts = _valid_counts(evaluate, arms, config.confirmation_items, CONFIRMATION_REPETITIONS) if finalists else {}
    passes = {arm: [2 * k > CONFIRMATION_REPETITIONS for k in row] for arm, row in counts.items()}
    paired = {f: (sum(1 for a, b in zip(passes[f], passes[incumbent]) if a and not b),
                  sum(1 for a, b in zip(passes[f], passes[incumbent]) if b and not a)) for f in finalists}
    result = replacement_decision(config, paired, finalists)
    result['rollouts'] = len(arms) * len(config.confirmation_items) * CONFIRMATION_REPETITIONS if finalists else 0
    return result


def select(config: SelectionConfig, incumbent: str, challengers: Sequence[str], evaluate: Evaluate) -> dict:
    """Elimination then confirmation; the incumbent is kept unless the test rejects for a finalist (REQ-011)."""
    elimination = eliminate(config, incumbent, challengers, evaluate)
    confirmation = confirm(config, incumbent, elimination['finalists'], evaluate)
    winner = confirmation['winner']
    return {'rule': config.rule, 'test': config.test, 'incumbent': incumbent,
            'selected': winner or incumbent, 'replaced': winner is not None,
            'elimination': elimination, 'confirmation': confirmation,
            'rollouts': elimination['rollouts'] + confirmation['rollouts']}


# --- decision journal and replay (T007; REQ-016) ------------------------------------------------------------------
#
# A journal holds everything a selection decision depends on: the configuration (with both slices), the arms, the
# recorded seeds and frozen hashes, and every scoring result in call order. ``replay_selection`` recomputes the
# decision from the journal alone, serving each recorded result to the same call; it never scores anything. The
# decision hash binds the decision to its inputs (configuration, arms, seeds, frozen hashes) and covers every
# identifier, integer count and boolean of the decision. The p-values and mean differences are recomputed and
# returned but left out of the hash: test (a)'s p-values go through libm (Clopper-Pearson bisection), whose last bits
# may differ across platforms. Every float that a decision bit depends on (a rejection, a drop) is hashed through
# that bit, so a platform difference that changed a decision is refused rather than accepted.

JOURNAL_SCHEMA = 'spec090-selection-journal/v1'
ELIMINATION_SCHEMA = 'spec090-elimination-journal/v1'   # an optimizer round: elimination only, no incumbent, no test
_JOURNAL_KEYS = frozenset({'schema', 'configuration', 'incumbent', 'challengers', 'seeds', 'frozen', 'results',
                           'decisionSha256'})
_CALL_KEYS = frozenset({'arms', 'items', 'repetitions', 'outcomes'})
_CONFIGURATION_KEYS = frozenset(inspect.signature(configure).parameters)
_ITEM_KEYS = ('elimination_items', 'confirmation_items')
_SHA256 = re.compile(r'sha256:[0-9a-f]{64}')


def _canonical(value) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False, allow_nan=False).encode()


def _digest(value) -> str:
    return 'sha256:' + hashlib.sha256(_canonical(value)).hexdigest()


def _serialized_configuration(configuration: Mapping) -> dict:
    if not isinstance(configuration, Mapping) or not set(configuration) <= _CONFIGURATION_KEYS:
        raise SelectionError('journal-configuration', 'the configuration must hold configure() arguments only')
    try:
        out = {key: [[i.id, i.text, i.fingerprint] for i in value] if key in _ITEM_KEYS else value
               for key, value in configuration.items()}
        return json.loads(_canonical(out))
    except (AttributeError, TypeError, ValueError) as error:
        raise SelectionError('journal-configuration', f'the configuration is not JSON-recordable: {error}') from error


def _configuration_arguments(serialized) -> dict:
    if not isinstance(serialized, Mapping):
        raise SelectionError('journal-configuration', 'the journal configuration must be an object')
    if not set(serialized) <= _CONFIGURATION_KEYS:
        raise SelectionError('journal-configuration', 'the journal configuration names an unknown argument')
    arguments = dict(serialized)
    for key in _ITEM_KEYS:
        rows = arguments.get(key)
        if not isinstance(rows, list) or any(not isinstance(r, list) or len(r) != 3
                                             or any(not isinstance(v, str) for v in r) for r in rows):
            raise SelectionError('journal-configuration', f'{key} must be a list of [id, text, fingerprint] rows')
        arguments[key] = [Item(*row) for row in rows]
    return arguments


def _configured(serialized) -> SelectionConfig:
    """``configure`` on a journal configuration; its own refusals keep their codes, malformed values get one."""
    arguments = _configuration_arguments(serialized)
    try:
        return configure(**arguments)
    except (SelectionError, stats.SizingError):
        raise
    except (TypeError, ValueError) as error:
        raise SelectionError('journal-configuration', f'invalid configuration value: {error}') from error


def _check_named(name: str, value, check) -> dict:
    if not isinstance(value, Mapping) or any(not isinstance(k, str) or not k or not check(v)
                                             for k, v in value.items()):
        raise SelectionError(f'journal-{name}', f'{name} must map names to valid values')
    return dict(value)


def _seeds(value) -> dict:
    return _check_named('seeds', value, lambda v: isinstance(v, int) and not isinstance(v, bool))


def _frozen(value) -> dict:
    return _check_named('frozen', value, lambda v: isinstance(v, str) and _SHA256.fullmatch(v) is not None)


def _arm_list(value) -> list[str]:
    if not isinstance(value, list) or any(not isinstance(a, str) for a in value):
        raise SelectionError('journal-arms', 'challengers must be a list of arm names')
    return list(value)


def inputs_sha256(configuration: Mapping, incumbent: str, challengers: Sequence[str], seeds: Mapping,
                  frozen: Mapping) -> str:
    """sha256 of everything a decision depends on besides the scoring results: the recorded configuration, the
    arms, the seeds and the frozen hashes."""
    return _digest({'configuration': configuration, 'incumbent': incumbent, 'challengers': list(challengers),
                    'seeds': dict(seeds), 'frozen': dict(frozen)})


def decision_sha256(result: Mapping, inputs: str) -> str:
    """sha256 binding a decision to its inputs (``inputs_sha256``): the decision's identifiers, integer counts and
    booleans, every one of them; its floats are left out."""
    if 'confirmation' not in result:   # an elimination-only decision (an optimizer round)
        elimination = result['elimination']
        core = {'rule': result['rule'], 'incumbent': None,
                'elimination': {'rounds': [[r['items'], r['arms'], r['dropped']] for r in elimination['rounds']],
                                'finalists': elimination['finalists'], 'stop': elimination['stop'],
                                'rollouts': elimination['rollouts'], 'prompts': elimination['prompts']}}
        return _digest({'inputs': inputs, 'decision': core})
    elimination, confirmation = result['elimination'], result['confirmation']
    core = {'rule': result['rule'], 'test': result['test'], 'incumbent': result['incumbent'],
            'selected': result['selected'], 'replaced': result['replaced'], 'rollouts': result['rollouts'],
            'elimination': {'rounds': [[r['items'], r['arms'], r['dropped']] for r in elimination['rounds']],
                            'finalists': elimination['finalists'], 'stop': elimination['stop'],
                            'rollouts': elimination['rollouts'], 'prompts': elimination['prompts']},
            'confirmation': {'tests': [[t['arm'], t['wins'], t['losses'], t['rejected']]
                                       for t in confirmation['tests']],
                             'winner': confirmation['winner'], 'rollouts': confirmation['rollouts']}}
    return _digest({'inputs': inputs, 'decision': core})


def journal_sha256(journal: Mapping) -> str:
    """sha256 of a journal's canonical JSON, by which a report or protocol can name it."""
    return _digest(journal)


def _decision(config: SelectionConfig, incumbent: str | None, challengers: list[str], evaluate: Evaluate,
              schema: str) -> dict:
    if schema == JOURNAL_SCHEMA:
        if incumbent is None:
            raise SelectionError('arm-names', 'a selection journal needs an incumbent')
        return select(config, incumbent, challengers, evaluate)
    if incumbent is not None:
        raise SelectionError('arm-names', 'an elimination journal has no incumbent')
    return {'rule': config.rule, 'incumbent': None, 'elimination': eliminate(config, None, challengers, evaluate)}


def journal_selection(configuration: Mapping, incumbent: str | None, challengers: Sequence[str], evaluate: Evaluate,
                      *, seeds: Mapping[str, int], frozen: Mapping[str, str], confirm: bool = True) -> dict:
    """Run a selection and return its journal (REQ-016 (a)).

    ``configuration`` holds the ``configure`` arguments; ``seeds`` the seeds the run used (for example the block
    order seed of REQ-013 (d)); ``frozen`` the frozen hashes it ran under (protocol, arms, code). Every result
    ``evaluate`` returns is checked and recorded in call order; the journal carries the decision hash, which binds
    the decision to the configuration, arms, seeds and frozen hashes. The journal is replayed before it is returned.
    ``confirm`` False records an elimination alone (``ELIMINATION_SCHEMA``, ``incumbent`` None): an optimizer
    round's survivor choice, which runs no replacement test.
    """
    _refuse_audit_reports([configuration, seeds, frozen])
    seeds, frozen = _seeds(seeds), _frozen(frozen)
    challengers = list(challengers)
    serialized = _serialized_configuration(configuration)
    config = _configured(serialized)
    results = []

    def recording(arms, items, repetitions):
        outcome = evaluate(arms, items, repetitions)
        _counts(outcome, arms, items, repetitions)
        results.append({'arms': list(arms), 'items': [i.id for i in items], 'repetitions': repetitions,
                        'outcomes': {arm: {i.id: list(outcome[arm][i.id]) for i in items} for arm in arms}})
        return outcome

    schema = JOURNAL_SCHEMA if confirm else ELIMINATION_SCHEMA
    decision = _decision(config, incumbent, challengers, recording, schema)
    journal = {'schema': schema, 'configuration': serialized, 'incumbent': incumbent,
               'challengers': challengers, 'seeds': seeds, 'frozen': frozen, 'results': results,
               'decisionSha256': decision_sha256(decision, inputs_sha256(serialized, incumbent, challengers, seeds,
                                                                         frozen))}
    replay_selection(journal)
    return journal


def _recorded_call(call, arms, items, repetitions, position: int):
    """A recorded result, served only to the exact call it was recorded for and only in its exact shape."""
    ids = [i.id for i in items]
    if (call['arms'] != list(arms) or call['items'] != ids or type(call['repetitions']) is not int
            or call['repetitions'] != repetitions):
        raise SelectionError('journal-mismatch', f'scoring call {position} differs from the recorded one')
    outcomes = call['outcomes']
    if (not isinstance(outcomes, Mapping) or set(outcomes) != set(arms)
            or any(not isinstance(row, Mapping) or set(row) != set(ids) for row in outcomes.values())):
        raise SelectionError('journal-mismatch', f'scoring call {position} records other arms or items')
    return outcomes


def replay_selection(journal: Mapping) -> dict:
    """Recompute a journal's decision from the journal alone (REQ-016 (b)); returns the decision and its hash.

    Refused: an unknown schema or key, a malformed configuration, arm list, seed or frozen hash, a scoring call that
    differs from the recorded one in arms, items or repetitions, a recorded result with other arms or items, a result
    left unused, and a recomputed decision hash that differs from the recorded one.
    """
    if not isinstance(journal, Mapping) or journal.get('schema') not in (JOURNAL_SCHEMA, ELIMINATION_SCHEMA):
        raise SelectionError('journal-schema', f'expected a {JOURNAL_SCHEMA} or {ELIMINATION_SCHEMA} journal')
    if set(journal) != _JOURNAL_KEYS:
        raise SelectionError('journal-keys', f'journal keys must be {sorted(_JOURNAL_KEYS)}')
    seeds, frozen = _seeds(journal['seeds']), _frozen(journal['frozen'])
    incumbent, challengers = journal['incumbent'], _arm_list(journal['challengers'])
    if not isinstance(incumbent, str) and not (incumbent is None and journal['schema'] == ELIMINATION_SCHEMA):
        raise SelectionError('journal-arms', 'the incumbent must be an arm name')
    calls = journal['results']
    if not isinstance(calls, list) or any(not isinstance(c, Mapping) or set(c) != _CALL_KEYS for c in calls):
        raise SelectionError('journal-results', 'results must be a list of recorded scoring calls')
    config = _configured(journal['configuration'])
    position = 0

    def recorded(arms, items, repetitions):
        nonlocal position
        if position >= len(calls):
            raise SelectionError('journal-mismatch', 'the replay asked for more scoring calls than were recorded')
        position += 1
        return _recorded_call(calls[position - 1], arms, items, repetitions, position)

    decision = _decision(config, incumbent, challengers, recorded, journal['schema'])
    if position != len(calls):
        raise SelectionError('journal-mismatch', f'{len(calls) - position} recorded scoring calls were not used')
    sha = decision_sha256(decision, inputs_sha256(journal['configuration'], incumbent, challengers, seeds, frozen))
    if sha != journal['decisionSha256']:
        raise SelectionError('journal-decision-mismatch', 'the replayed decision or its inputs differ from the '
                                                          'recorded ones')
    return {'decision': decision, 'sha256': sha}


# --- optimizer selection step (T014; REQ-019) ---------------------------------------------------------------------
#
# Under this specification GEPA and APO keep generating skill-body candidates as in SPEC-072, but which candidate a
# run returns is chosen here: the paired selection of the seed (incumbent) against the generated candidates, with
# its journal. Scoring goes through the run's own session, so budgets, resume and replay apply unchanged; a prompt's
# repetition outcome is its first-attempt D4 validity.

OPTIMIZER_FIXED = ('challengers',)


def check_optimizer_selection(configuration: Mapping) -> dict:
    """Validate an optimizer's selection configuration before the run: ``configure`` arguments without
    ``challengers`` (set from the candidates generated), checked for every number of candidates from 1 to the OD-7
    maximum, since the elimination capacity and the rules' feasibility depend on it."""
    if not isinstance(configuration, Mapping) or any(key in configuration for key in OPTIMIZER_FIXED):
        raise SelectionError('optimizer-selection', 'the selection configuration must not set challengers')
    serialized = _serialized_configuration(configuration)
    maximum = serialized.get('max_candidates')
    if isinstance(maximum, bool) or not isinstance(maximum, int) or maximum < 1:
        raise SelectionError('optimizer-selection', 'the selection configuration needs max_candidates (OD-7)')
    for count in range(1, maximum + 1):
        _configured({**serialized, 'challengers': count})
    return serialized


def _session_evaluate(bodies: Mapping[str, str], session_evaluate: Callable) -> Evaluate:
    """An ``evaluate`` over a run's session: each arm's skill body is scored through ``Session.evaluate``; a prompt's
    repetition outcome is its first-attempt D4 validity."""
    def evaluate(arms, items, repetitions):
        out = {}
        for arm in arms:
            vectors = session_evaluate(bodies[arm], [i.id for i in items], repetitions)
            if vectors is None:
                raise SelectionError('optimizer-run-stopped', 'the run stopped before the selection finished')
            by_case: dict[str, list[bool]] = {}
            for vector in vectors:
                by_case.setdefault(vector['caseId'], []).append(bool(vector['d4FirstAttempt']))
            out[arm] = by_case
        return out
    return evaluate


def _digests(journal: Mapping) -> dict:
    return {'inputsSha256': inputs_sha256(journal['configuration'], journal['incumbent'], journal['challengers'],
                                          journal['seeds'], journal['frozen']),
            'decisionSha256': journal['decisionSha256'], 'journalSha256': journal_sha256(journal)}


def optimizer_selection(configuration: Mapping, incumbent: tuple[str, str], candidates: Sequence[tuple[str, str]],
                        session_evaluate: Callable, *, seeds: Mapping[str, int], frozen: Mapping[str, str]) -> dict:
    """The paired selection over an optimizer's candidates (REQ-019 (a)).

    ``incumbent`` and ``candidates`` are (sha256, skill body) pairs; ``session_evaluate(body, case_ids, repetitions)``
    is the run's ``Session.evaluate``, returning reward vectors or None when the run stops. Returns the selected
    sha256, whether the seed was replaced, the decision and journal hashes and the journal itself.
    """
    bodies = dict([incumbent, *candidates])
    if len(bodies) != len(candidates) + 1:
        raise SelectionError('arm-names', 'candidate digests must be distinct from each other and from the seed')
    check_optimizer_selection(configuration)
    journal = journal_selection({**configuration, 'challengers': len(candidates)}, incumbent[0],
                                [sha for sha, _ in candidates], _session_evaluate(bodies, session_evaluate),
                                seeds=seeds, frozen=frozen)
    decision = replay_selection(journal)['decision']
    return {'selected': decision['selected'], 'replaced': decision['replaced'], **_digests(journal),
            'journal': journal}


def _hex(digest: str | None) -> str | None:
    return None if digest is None else digest.removeprefix('sha256:')


class SelectionRecorder:
    """The ``selection`` entries of one optimizer run, in order: every round's elimination and the final selection.

    A live run appends each entry; a resume compares the entries already journaled, in order, and appends the rest;
    a replay compares every entry and appends none. A difference (other evaluations, other parameters) makes a replay
    diverge and a resume refuse (``resume-diverged``). ``resumable_stops`` (quota stops) record nothing, since the
    resume repeats that step.
    """

    def __init__(self, session, *, resumable_stops: Sequence[str]):
        self.session, self.resumable_stops = session, tuple(resumable_stops)
        self.recorded = [e for e in session.store.read_journal() if e['kind'] == 'selection']
        self.position = 0

    def record(self, result: Mapping) -> bool:
        """Bind one outcome (hashes, or a refusal code); False when it differs from the recorded one."""
        session = self.session
        if session.stop in self.resumable_stops:
            return True
        entry = {'kind': 'selection', 'inputsSha256': _hex(result.get('inputsSha256')),
                 'decisionSha256': _hex(result.get('decisionSha256')),
                 'journalSha256': _hex(result.get('journalSha256')), 'refused': result['refused']}
        index, self.position = self.position, self.position + 1
        if index < len(self.recorded):
            if self.recorded[index] == entry:
                return True
        elif not session.replay:
            session.store.append_journal(entry)
            return True
        if session.replay:
            session.stop = 'replay-diverged'
        else:
            session.stop, session.refusal = 'refused', 'resume-diverged'
        return False

    def unused(self) -> bool:
        return self.position < len(self.recorded)


def _refuse_run(session, error, resumable_stops: Sequence[str]) -> dict:
    """A selection that cannot finish is a run refusal, unless a resumable stop (a quota) interrupted it."""
    if session.refusal is None and session.stop not in resumable_stops:
        session.stop, session.refusal = 'refused', f'selection-{error.code}'
    return {'refused': error.code}


def round_budget(configuration: Mapping) -> int:
    """The most rollouts one optimizer round's elimination can spend: the elimination budget the cap leaves after
    the confirmation reserve (the same for every number of candidates; read at one)."""
    return _configured({**_serialized_configuration(configuration), 'challengers': 1}).elimination_budget


def session_round(session, recorder: SelectionRecorder, configuration: Mapping,
                  candidates: Sequence[tuple[str, str]], *, seeds: Mapping[str, int], frozen: Mapping[str, str],
                  blocking_stops: Sequence[str]) -> list[str] | None:
    """One optimizer round's survivors (SC-024, owner decision of 2026-11-29): the configured paired elimination
    among the round's candidates on the synchronized elimination slice, with no replacement test. Returns the
    finalists (the survivors), or None when the run stopped or the elimination was refused (a run refusal).

    Search stops (the optimizer-call or rollout cap mid-round) still let the round's candidates compete, as for the
    final selection; a ``blocking_stops`` stop or a refusal does not. A round whose budget would eat into the final
    selection's cap is not run: the run stops with ``selection-reserve``, a search stop, and the final selection
    takes the candidates already accepted."""
    if session.refusal is not None or session.stop in blocking_stops:
        return None
    bodies = dict(candidates)
    if len(bodies) != len(candidates) or len(candidates) < 2:
        raise SelectionError('arm-names', 'a round needs at least two distinct candidates')
    if session.budget['maxRollouts'] - session.rollouts < round_budget(configuration) + configuration['cap']:
        session.stop = session.stop or 'selection-reserve'
        return None
    stop, session.stop = session.stop, None
    try:
        journal = journal_selection({**configuration, 'challengers': len(candidates)}, None,
                                    [sha for sha, _ in candidates], _session_evaluate(bodies, session.evaluate),
                                    seeds=seeds, frozen=frozen, confirm=False)
        result = {**_digests(journal), 'refused': None,
                  'finalists': replay_selection(journal)['decision']['elimination']['finalists']}
    except (SelectionError, stats.SizingError) as error:
        result = _refuse_run(session, error, recorder.resumable_stops)
    session.stop = session.stop or stop
    if not recorder.record(result) or result['refused'] is not None:
        return None
    return result['finalists']


def session_selection(session, recorder: SelectionRecorder, configuration: Mapping, incumbent: tuple[str, str],
                      candidates: Sequence[tuple[str, str]], *, seeds: Mapping[str, int], frozen: Mapping[str, str],
                      blocking_stops: Sequence[str]) -> dict:
    """``optimizer_selection`` at the end of an optimizer run, within the run's session: the replacement test runs
    once per run, on the run's final challengers against the seed.

    As for APO's final evaluation, any search stop (no improvement, the optimizer-call or rollout cap) still allows
    the selection's evaluations within budget, while a ``blocking_stops`` stop (quota, diverged replay) or a refusal
    leaves no selection. A selection that cannot run, or a run with no candidate that stopped that way, selects
    nothing and is refused at run level (``session.refusal``); it never falls back to the optimizer's own ranking.
    The outcome is bound through ``recorder``, except with no candidate.
    """
    if session.refusal is not None or session.stop in blocking_stops:
        result = {'selected': None, 'replaced': False, 'refused': 'run-stopped', 'candidates': len(candidates)}
    elif not candidates:
        return {'selected': incumbent[0], 'replaced': False, 'refused': None, 'candidates': 0}
    else:
        stop, session.stop = session.stop, None
        try:
            result = optimizer_selection(configuration, incumbent, candidates, session.evaluate, seeds=seeds,
                                         frozen=frozen)
            result.update(refused=None, candidates=len(candidates))
        except (SelectionError, stats.SizingError) as error:
            result = {'selected': None, 'replaced': False, 'candidates': len(candidates),
                      **_refuse_run(session, error, recorder.resumable_stops)}
        session.stop = session.stop or stop
    if not recorder.record(result):
        result = {**result, 'selected': None, 'replaced': False}
    return result


def replay_left_entries(session, recorder: SelectionRecorder) -> bool:
    """On replay, whether the replay took other choices than the run: journaled calls, evaluations or selection
    entries left unused (as when a run is replayed without its selection)."""
    return bool(session.replay and (session.position < len(session.journal) or recorder.unused()))


# --- audit set (T011; REQ-012, REQ-027, REQ-036) ------------------------------------------------------------------
#
# The audit set is frozen by sha256 at the OD-5 size and disjoint, by identifier, fingerprint and normalized text,
# from every selection slice, development set, held-out split, reserve and twin. Selection never reads it: a
# selection is configured with the audit's guard, a set of hashes of its keys (never the items), and refuses a slice
# item that matches one. The audit scores each selection's chosen candidate (and its incumbent when replaced) once,
# with exact 1 - alpha intervals (OD-1), and its report can never enter a selection, a journal or a run's choice.

AUDIT_REPORT_SCHEMA = 'spec090-audit-report/v1'
_HEX64 = re.compile(r'[0-9a-f]{64}')


def _item_keys(items: Sequence[Item]) -> set[str]:
    keys = set()
    for item in items:
        keys |= {f'id:{item.id}', f'fingerprint:{item.fingerprint}', f'text:{normalized_text(item.text)}'}
    return keys


def _key_hash(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


@dataclass(frozen=True)
class AuditSet:
    """A frozen audit set. Construction checks the digest, so a set cannot carry another set's identity."""

    items: tuple[Item, ...]
    digest: str

    def __post_init__(self):
        if not self.items or any(not isinstance(i, Item) for i in self.items):
            raise SelectionError('audit-size', 'an audit set holds at least one Item')
        if slice_digest(self.items) != self.digest:
            raise SelectionError('audit-not-frozen', 'the audit digest does not match its items')

    def guard(self) -> list[str]:
        """Hashes of every audit item's identifier, fingerprint and normalized text; a selection is configured with
        these, never with the items."""
        return sorted(_key_hash(key) for key in _item_keys(self.items))

    @property
    def identity(self) -> str:
        """Order-independent identity of the audit items (the digest of the guard), by which scorings are counted:
        reordering or refreezing the same items does not give a fresh audit set."""
        return _digest(self.guard())


def freeze_audit(items: Sequence[Item], *, size: int, sha256: str) -> AuditSet:
    """The audit set at the OD-5 ``size``, checked against the digest it was frozen under (REQ-012)."""
    items = tuple(items)
    if any(not isinstance(i, Item) for i in items):
        raise ValueError('audit items must be Item')
    if isinstance(size, bool) or not isinstance(size, int) or size < 1 or len(items) != size:
        raise SelectionError('audit-size', f'the audit set holds {len(items)} items, OD-5 requires {size!r}')
    for key in ('id', 'fingerprint', 'text'):
        values = [normalized_text(i.text) if key == 'text' else getattr(i, key) for i in items]
        if len(set(values)) != len(values):
            raise SelectionError('duplicate-item', f'the audit set repeats an item {key}')
    if sha256 != slice_digest(items):
        raise SelectionError('audit-not-frozen', f'the audit digest differs from the frozen {sha256!r}')
    return AuditSet(items, sha256)


def check_disjoint_from_audit(audit: AuditSet, **sets: Sequence[Item]) -> None:
    """The freeze check (REQ-012, REQ-027): refuse any named set (selection slices, development sets, held-out splits)
    sharing an identifier, fingerprint or normalized text with the audit set. The reserve and twin leakage check of
    SC-029 (normalized word windows) is the freeze script's, not this function's."""
    audit_keys = _item_keys(audit.items)
    for name, items in sets.items():
        shared = _item_keys(items) & audit_keys
        if shared:
            raise SelectionError('audit-overlap', f'{name} shares {len(shared)} key(s) with the audit set')


def _check_audit_guard(guard, slices: Sequence[Sequence[Item]]) -> None:
    if (not isinstance(guard, (list, tuple)) or not guard
            or any(not isinstance(h, str) or not _HEX64.fullmatch(h) for h in guard)):
        raise SelectionError('audit-guard', 'the audit guard must be a non-empty list of 64-hex hashes')
    hashes = set(guard)
    for items in slices:
        for item in items:
            if any(_key_hash(key) in hashes for key in _item_keys([item])):
                raise SelectionError('audit-item-in-selection', f'selection item {item.id!r} is an audit item')


def _refuse_audit_reports(value, depth: int = 0) -> None:
    """REQ-036: an audit report never enters a selection, its journal or a choice between runs."""
    if isinstance(value, AuditReport) or (isinstance(value, Mapping) and value.get('schema') == AUDIT_REPORT_SCHEMA):
        raise SelectionError('audit-result-input', 'an audit result cannot be an input to a choice')
    if depth > 8:
        return
    if isinstance(value, Mapping):
        for inner in value.values():
            _refuse_audit_reports(inner, depth + 1)
    elif isinstance(value, (list, tuple)):
        for inner in value:
            _refuse_audit_reports(inner, depth + 1)


@dataclass(frozen=True)
class AuditReport:
    """One audit scoring: majority-pass counts and exact two-sided 1 - alpha intervals per scored arm."""

    value: Mapping

    def to_dict(self) -> dict:
        return json.loads(_canonical(dict(self.value)))


AUDIT_RESERVATION_SCHEMA = 'spec090-audit-reservation/v1'
_LEDGER_KEYS = {AUDIT_REPORT_SCHEMA: {'auditIdentity', 'arms'}, AUDIT_RESERVATION_SCHEMA: {'auditIdentity', 'arms'}}


class AuditLedger:
    """The audit scorings made or attempted so far, from stored records (reports and reservations).

    An arm is scored at most once per audit set, as a winner or as an incumbent; a reservation is recorded before
    any rollout, so an attempt that fails after spending rollouts still counts. The caller persists ``records``.
    """

    def __init__(self, records: Sequence[Mapping] = ()):
        self.records: list[dict] = []
        for record in records:
            self._add(record)

    def _add(self, record: Mapping) -> None:
        keys = _LEDGER_KEYS.get(record.get('schema')) if isinstance(record, Mapping) else None
        if (keys is None or not keys <= set(record) or not isinstance(record['auditIdentity'], str)
                or not isinstance(record['arms'], (list, Mapping))):
            raise SelectionError('audit-ledger', 'the ledger holds audit reports and reservations only')
        self.records.append(dict(record))

    def scored(self, audit: AuditSet) -> set[str]:
        """Every arm already scored, or reserved for scoring, on this audit set."""
        return {arm for r in self.records if r['auditIdentity'] == audit.identity for arm in r['arms']}


def score_audit(audit: AuditSet, journal: Mapping, evaluate: Evaluate, *, alpha: float,
                ledger: AuditLedger) -> AuditReport:
    """Score a selection's chosen candidate on the audit set, once, and its incumbent when it replaced one, unless
    that incumbent was already scored (REQ-012, REQ-036).

    The decision comes from replaying ``journal``, so only a recorded selection's choice is scored. That selection
    must have been configured with this audit set's guard (REQ-027), and its slices must not share a key with the
    audit set. An arm already scored or reserved on this audit set (as winner or incumbent) is not scored again; the
    chosen candidate already scored is refused. ``alpha`` is the OD-1 level of the exact two-sided Clopper-Pearson
    intervals on each arm's majority-pass share.
    """
    alpha = _unit('alpha', alpha)
    if alpha >= 0.5:
        raise ValueError(f'alpha must lie in (0, 0.5), got {alpha!r}')
    if not isinstance(audit, AuditSet):
        raise ValueError('audit must be an AuditSet')
    if not isinstance(journal, Mapping) or journal.get('schema') != JOURNAL_SCHEMA:
        raise SelectionError('journal-schema', 'only a selection journal (with its replacement test) is audited')
    decision = replay_selection(journal)['decision']
    configuration = _configuration_arguments(journal['configuration'])
    if configuration.get('audit_guard') != audit.guard():
        raise SelectionError('audit-guard', 'the selection was not configured with this audit set\'s guard')
    check_disjoint_from_audit(audit, elimination=configuration['elimination_items'],
                              confirmation=configuration['confirmation_items'])
    selected, incumbent = decision['selected'], decision['incumbent']
    done = ledger.scored(audit)
    if selected in done:
        raise SelectionError('audit-already-scored', f'{selected!r} was already scored on this audit set')
    arms = [selected] + ([incumbent] if decision['replaced'] and incumbent not in done else [])
    ledger._add({'schema': AUDIT_RESERVATION_SCHEMA, 'auditIdentity': audit.identity, 'arms': arms,
                 'journalSha256': journal_sha256(journal)})
    counts = _valid_counts(evaluate, arms, audit.items, CONFIRMATION_REPETITIONS)
    n = len(audit.items)
    arms_report = {}
    for arm in arms:
        passing = sum(1 for k in counts[arm] if 2 * k > CONFIRMATION_REPETITIONS)
        arms_report[arm] = {'passing': passing, 'share': passing / n,
                            'interval': [stats.clopper_pearson_lower(passing, n, alpha / 2),
                                         stats.clopper_pearson_upper(passing, n, alpha / 2)]}
    report = {'schema': AUDIT_REPORT_SCHEMA, 'auditSha256': audit.digest, 'auditIdentity': audit.identity,
              'journalSha256': journal_sha256(journal), 'selected': selected,
              'incumbent': incumbent if decision['replaced'] else None,
              'incumbentScoredEarlier': bool(decision['replaced'] and incumbent in done), 'prompts': n,
              'alpha': alpha, 'arms': arms_report, 'rollouts': len(arms) * n * CONFIRMATION_REPETITIONS}
    ledger._add(report)
    return AuditReport(report)
