# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-083 T005: capability versus regression evaluation, offline.

Implements ``specs/083-capability-regression-evals/contracts/regression-protocol.md``:
sealed registrations, the use ledger, pairing of two SPEC-082 jobs, the task-clustered
non-inferiority bound with its Jeffreys floor, the bootstrap and lineage sensitivity
checks, missing-outcome bounds, pass@k and pass^k, the decision table, the regression
summary with confirmation trials, acknowledgements and the bounded claim text.

Pure functions over records: no clock, host, model or network. Refusals raise
``RegressionError`` with a reason code and a JSON Pointer. Nothing here runs a trial,
grants anything or moves a promotion label (``executionAuthorization`` is false).
"""
from __future__ import annotations

from collections.abc import Iterable, Mapping
from datetime import datetime
from decimal import ROUND_CEILING, ROUND_FLOOR, ROUND_HALF_EVEN, Decimal
from fractions import Fraction
from hashlib import sha256
import json
import math
from typing import NoReturn

from .harness_plain import exact
from .harness_task_corpus import CorpusError
from .harness_trials import PINNED_RULE_SHA256, validate_trial

REGISTRATION = "braid-harness-regression-registration/v0.1"
LEDGER_ENTRY = "braid-harness-regression-ledger-entry/v0.1"
REPORT = "braid-harness-regression-report/v0.1"
ACKNOWLEDGEMENT = "braid-harness-regression-acknowledgement/v0.1"

MARGIN = Fraction(1, 10)  # OD-1
ALPHA = 0.05  # OD-1, one-sided
MIN_TASKS, MIN_TRIALS = 20, 5  # REQ-010
MAX_USES = 5  # OD-5
SOFT_DROP = Fraction(2, 5)  # REQ-006
CONFIRM_TASKS, CONFIRM_TRIALS = 5, 10  # REQ-006
D3_LINEAGES = 29  # SPEC-049 D3 reference minimum at delta = 0.10
VIOLATION_KINDS = ("declared-effect", "authority", "containment")
STOPS = ("d6-condition", "quota-cap", "infrastructure-threshold")
VERDICTS = ("noninferior", "inferior", "inconclusive", "invalid", "blocked")

FIXED = {
    "format": REGISTRATION, "class": "regression", "split": "private-holdout", "margin": "0.10", "alpha": "0.05",
    "estimand": "mean-task-difference-v0.1", "uncertaintyMethod": "task-clustered-t-with-jeffreys-floor-v0.1",
    "clusterLevel": "task", "missingOutcomeRule": "worst-case-primary-v0.1",
    "confirmationRule": {"maxTasks": 5, "extraTrialsPerArm": 10, "dropThreshold": "0.4"},
    "infrastructure": {"maxArmRate": "0.10", "maxArmDifference": "0.05", "maxReruns": 2},
    "executionAuthorization": False,
}
FIELDS = frozenset(FIXED) | {
    "registrationId", "baselineSha256", "candidateSha256", "corpusManifestSha256", "splitManifestSha256", "tasks",
    "taskListSha256", "sensitivity", "pinnedProfileSha256", "stoppingRules", "reportedK", "powerAssumption",
    "sealedAt", "sealSha256"}
INFRA_RATE, INFRA_DIFFERENCE = Fraction(1, 10), Fraction(1, 20)  # OD-4
RESAMPLES = 10000
BOOT_LOWER_RANK, BOOT_UPPER_RANK = 500, 9500  # 1-based: ceil(alpha B), ceil((1 - alpha) B)


class RegressionError(ValueError):
    def __init__(self, code: str, pointer: str = ""):
        super().__init__(f"{code} at {pointer or '/'}")
        self.code, self.pointer = code, pointer


def _require(condition: bool, code: str, pointer: str = "") -> None:
    if not condition:
        raise RegressionError(code, pointer)


def _exact(value):
    """What the JSON of a value from a caller says, so that what is compared is what is hashed."""
    try:
        return exact(value)
    except (TypeError, ValueError, RecursionError):
        raise RegressionError("not-json") from None


def canonical(value) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def digest(value) -> str:
    return sha256(canonical(value)).hexdigest()


def seal(registration: Mapping) -> dict:
    """The registration with ``taskListSha256`` and ``sealSha256`` computed."""
    record = {k: v for k, v in registration.items() if k != "sealSha256"}
    record["taskListSha256"] = digest(record["tasks"])
    record["sealSha256"] = digest(record)
    return record


def task_key(ref: Mapping) -> str:
    _require(isinstance(ref, Mapping) and len(ref) == 1 and set(ref) <= {"taskId", "privateCommitment"},
             "task-ref", "/taskRef")
    return next(iter(ref.values()))


# --- Registration and ledger (REQ-003, REQ-004) ---------------------------------------

def validate_registration(reg: Mapping, split_members: Iterable[str]) -> None:
    """Refuse a registration that is incomplete, altered after sealing or off the split."""
    reg = _exact(reg)
    members = set(split_members)
    for name in sorted(FIELDS):
        _require(name in reg, "missing-field", f"/{name}")
    for name in sorted(reg):
        _require(name in FIELDS, "unknown-field", f"/{name}")
    for name, value in FIXED.items():
        _require(reg[name] == value, "fixed-value", f"/{name}")
    _require(reg["baselineSha256"] != reg["candidateSha256"], "same-variant", "/candidateSha256")
    sens = reg["sensitivity"]
    _require(isinstance(sens, Mapping) and sens.get("lineage") == "lineage-mean-t-v0.1"
             and isinstance(sens.get("bootstrap"), Mapping)
             and sens["bootstrap"].get("resamples") == RESAMPLES and sens["bootstrap"].get("generator") == "pcg64-v0.1"
             and type(sens["bootstrap"].get("seed")) is int and 0 <= sens["bootstrap"]["seed"] < 1 << 128,
             "fixed-value", "/sensitivity")
    rules = reg["stoppingRules"]
    _require(isinstance(rules, list) and rules and len(set(rules)) == len(rules) and set(rules) <= set(STOPS),
             "stopping-rules", "/stoppingRules")
    tasks = reg["tasks"]
    _require(isinstance(tasks, list) and tasks, "tasks", "/tasks")
    seen = set()
    for i, task in enumerate(tasks):
        _require(isinstance(task, Mapping) and set(task) == {"taskRef", "lineage", "trialsPerArm"}, "tasks",
                 f"/tasks/{i}")
        key = task_key(task["taskRef"])
        _require(key not in seen, "duplicate-task", f"/tasks/{i}/taskRef")
        _require(key in members, "not-holdout", f"/tasks/{i}/taskRef")
        _require(type(task["trialsPerArm"]) is int and task["trialsPerArm"] >= 1, "trials-per-arm",
                 f"/tasks/{i}/trialsPerArm")
        seen.add(key)
    ks = reg["reportedK"]
    smallest = min(t["trialsPerArm"] for t in tasks)
    _require(isinstance(ks, list) and ks and all(type(k) is int and 1 <= k <= smallest for k in ks)
             and ks == sorted(set(ks)), "k-exceeds-n", "/reportedK")
    power = reg["powerAssumption"]
    _require(isinstance(power, Mapping) and set(power) == {"taskDifferenceSd", "margin", "alpha", "tasks"}
             and power["margin"] == "0.10" and power["alpha"] == "0.05" and power["tasks"] == len(tasks),
             "power-assumption", "/powerAssumption")
    _instant(reg["sealedAt"], "/sealedAt")
    _require(reg["taskListSha256"] == digest(tasks), "changed-after-seal", "/taskListSha256")
    body = {k: v for k, v in reg.items() if k != "sealSha256"}
    _require(reg["sealSha256"] == digest(body), "changed-after-seal", "/sealSha256")


def _instant(text, pointer: str) -> datetime:
    """An RFC 3339 timestamp with an explicit offset, as an aware datetime."""
    try:
        moment = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except (AttributeError, ValueError):
        raise RegressionError("timestamp", pointer) from None
    _require(moment.utcoffset() is not None, "timestamp", pointer)
    return moment


def check_seal_time(reg: Mapping, trials: Iterable[Mapping]) -> None:
    """The seal must precede the first attempt of any trial, compared as instants."""
    sealed = _instant(reg["sealedAt"], "/sealedAt")
    starts = [_instant(a["startedAt"], "/trials") for t in trials for a in t["attempts"]]
    _require(not starts or sealed < min(starts), "sealed-after-start", "/sealedAt")


def ledger_uses(entries: Iterable[Mapping], split: str) -> tuple[list[str], bool]:
    """(registration hashes used against ``split``, whether a leak or refresh closed it); refuses a broken chain."""
    chain = [e for e in map(_exact, entries) if e["splitManifestSha256"] == split]
    previous = None
    for i, entry in enumerate(chain):
        _require(entry.get("format") == LEDGER_ENTRY and entry["sequence"] == i + 1
                 and entry["previousEntrySha256"] == previous, "ledger-chain", f"/{i}")
        _require(entry["kind"] in ("use", "suspected-leak", "refresh")
                 and (entry["kind"] == "use") == (entry["registrationSha256"] is not None), "ledger-chain", f"/{i}/kind")
        previous = digest(entry)
    return ([e["registrationSha256"] for e in chain if e["kind"] == "use"],
            any(e["kind"] != "use" for e in chain))


def check_can_seal(entries: Iterable[Mapping], split: str) -> None:
    uses, closed = ledger_uses(entries, split)
    _require(not closed, "ledger-leak")
    _require(len(uses) < MAX_USES, "ledger-exhausted")


# --- Arithmetic (contract §4) ---------------------------------------------------------

_M128, _M64 = (1 << 128) - 1, (1 << 64) - 1
_MULT, _INC = 0x2360ed051fc65da44385df649fccf645, 0xda3e39cb94b95bdb4f9b1d2b2f6c0a13


class PCG64:
    """``pcg64-v0.1``: PCG XSL-RR 128/64 with the contract's constants and seeding."""

    def __init__(self, seed: int):
        self.state = ((seed & _M128) * _MULT + _INC) & _M128

    def next(self) -> int:
        self.state = (self.state * _MULT + _INC) & _M128
        x, rot = ((self.state >> 64) ^ self.state) & _M64, self.state >> 122
        return ((x >> rot) | (x << (-rot & 63))) & _M64

    def below(self, bound: int) -> int:
        limit = (1 << 64) - (1 << 64) % bound
        x = self.next()
        while x >= limit:
            x = self.next()
        return x % bound


def _beta_fraction(a: float, b: float, x: float) -> float:
    c, d = 1.0, 1 - (a + b) * x / (a + 1)
    d = 1 / d
    h = d
    for m in range(1, 400):
        e = m * (b - m) * x / ((a - 1 + 2 * m) * (a + 2 * m))
        d, c = 1 / (1 + e * d), 1 + e / c
        h *= d * c
        e = -(a + m) * (a + b + m) * x / ((a + 2 * m) * (a + 1 + 2 * m))
        d, c = 1 / (1 + e * d), 1 + e / c
        h *= d * c
    return h


def _incomplete_beta(a: float, b: float, x: float) -> float:
    front = math.exp(math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b) + a * math.log(x) + b * math.log(1 - x))
    flip = x >= (a + 1) / (a + b + 2)
    return 1 - front * _beta_fraction(b, a, 1 - x) / b if flip else front * _beta_fraction(a, b, x) / a


def t_quantile(p: float, nu: int) -> float:
    """Upper quantile of Student's t on ``nu`` degrees of freedom, ``0.5 < p < 1``, by bisection."""
    lo, hi = 0.0, 50.0
    while hi - lo > 1e-13:
        mid = (lo + hi) / 2
        upper_tail = 0.5 * _incomplete_beta(nu / 2, 0.5, nu / (nu + mid * mid))
        lo, hi = (mid, hi) if 1 - upper_tail < p else (lo, mid)
    return (lo + hi) / 2


def decimal12(value, rounding=ROUND_HALF_EVEN) -> str:
    text = format(Decimal(repr(float(value))).quantize(Decimal("1e-12"), rounding=rounding), "f")
    return "0.000000000000" if text == "-0.000000000000" else text


def region(lower: float, upper: float) -> str:
    """§5 step 6 on bounds rounded outward to 12 places."""
    if Decimal(decimal12(lower, ROUND_FLOOR)) > -Decimal("0.1"):
        return "noninferior"
    return "inferior" if Decimal(decimal12(upper, ROUND_CEILING)) < -Decimal("0.1") else "inconclusive"


def pass_at_k(c: int, n: int, k: int) -> Fraction:
    _require(1 <= k <= n, "k-exceeds-n")
    return 1 - Fraction(math.comb(n - c, k), math.comb(n, k))


def pass_hat_k(c: int, n: int, k: int) -> Fraction:
    _require(1 <= k <= n, "k-exceeds-n")
    return Fraction(math.comb(c, k), math.comb(n, k))


def _sd(values: list) -> float:
    mean = sum(values, Fraction(0)) / len(values)
    return math.sqrt(sum((v - mean) ** 2 for v in values) / (len(values) - 1))


def _bounds(mean, se: float, q: float) -> dict:
    lower, upper = float(mean) - q * se, float(mean) + q * se
    return {"delta": decimal12(mean), "lower": decimal12(lower, ROUND_FLOOR), "upper": decimal12(upper, ROUND_CEILING),
            "region": region(lower, upper)}


def _counts(arm: Mapping, analysis: str, side: str) -> tuple[int, int]:
    """(successes, valid trials) of one arm of one task under a missing-outcome analysis (§4.5)."""
    missing = arm["missing"] * (analysis != "complete-case")
    imputed_success = (analysis == "primary") == (side == "baseline")
    return arm["pass"] + missing * imputed_success, arm["pass"] + arm["fail"] + missing


def _jeffreys_variance(c: int, v: int) -> float:
    p = (c + 0.5) / (v + 1)
    return p * (1 - p) / v


def primary_bound(rows: list) -> dict:
    """Δ and the task-clustered bound with the Jeffreys floor over (lineage, (cc, vc), (cb, vb)) rows."""
    T = len(rows)
    diffs = [Fraction(cc, vc) - Fraction(cb, vb) for _, (cc, vc), (cb, vb) in rows]
    mean = sum(diffs, Fraction(0)) / T

    se_task = _sd(diffs) / math.sqrt(T)
    se_floor = math.sqrt(sum(_jeffreys_variance(*cand) + _jeffreys_variance(*base) for _, cand, base in rows)) / T
    q = t_quantile(1 - ALPHA, T - 1)
    return {"T": T, "seTask": decimal12(se_task), "seFloor": decimal12(se_floor), "q": decimal12(q),
            **_bounds(mean, max(se_task, se_floor), q), "_diffs": diffs}


def bootstrap(diffs: list, seed: int) -> dict:
    T, rng = len(diffs), PCG64(seed)
    scale = math.lcm(*(d.denominator for d in diffs))  # exact integer sums, one division per bound
    scaled = [d.numerator * (scale // d.denominator) for d in diffs]
    sums = sorted(sum(scaled[rng.below(T)] for _ in range(T)) for _ in range(RESAMPLES))
    lower = float(Fraction(sums[BOOT_LOWER_RANK - 1], scale * T))
    upper = float(Fraction(sums[BOOT_UPPER_RANK - 1], scale * T))
    return {"lower": decimal12(lower, ROUND_FLOOR), "upper": decimal12(upper, ROUND_CEILING),
            "region": region(lower, upper)}


def lineage_check(rows: list, diffs: list) -> dict:
    groups: dict[str, list] = {}
    for (lineage, _, _), d in zip(rows, diffs):
        groups.setdefault(lineage, []).append(d)
    if len(groups) < 2:
        return {"computable": False}
    means = [sum(v, Fraction(0)) / len(v) for v in groups.values()]
    mean = sum(means, Fraction(0)) / len(means)
    return {"computable": True, "lineages": len(means),
            **_bounds(mean, _sd(means) / math.sqrt(len(means)), t_quantile(1 - ALPHA, len(means) - 1))}


# --- Pairing (contract §4.1) ----------------------------------------------------------

def _arm_counts(records: list[Mapping]) -> dict[str, dict]:
    tally: dict[str, dict] = {}
    for record in records:
        outcome = {"pass": "pass", "fail": "fail", "infra-error": "infra", "not-attempted": "missing"}[record["outcome"]]
        counts = tally.setdefault(task_key(record["taskRef"]), {"pass": 0, "fail": 0, "missing": 0, "infra": 0})
        counts[outcome] += 1
    return tally


def _validated(records: Iterable[Mapping], pinned: str, arm: str) -> list[Mapping]:
    records = list(map(_exact, records))
    for i, record in enumerate(records):
        try:
            validate_trial(record, pinned)
        except CorpusError as error:
            raise RegressionError(error.code, f"/{arm}/{i}{error.pointer}") from None
    return records


def _validity_causes(reg, arms, counts, split_members, ledger) -> list[str]:
    registered = {task_key(t["taskRef"]): t["trialsPerArm"] for t in reg["tasks"]}
    causes = set()
    for arm in ("baseline", "candidate"):
        other = "candidate" if arm == "baseline" else "baseline"
        for key in counts[arm]:
            if key not in registered:
                causes.add("unregistered-task")
            if key not in split_members:
                causes.add("not-holdout")
        for key, planned in registered.items():
            tally = counts[arm].get(key)
            if tally is None and key in counts[other]:
                causes.add("one-arm-task")
            if sum((tally or {}).values()) != planned:
                causes.add("trial-count-mismatch")
    run_ids = [a["runId"] for arm in arms.values() for t in arm for a in t["attempts"]]
    if len(run_ids) != len(set(run_ids)):
        causes.add("run-id-reuse")
    if any(digest(t["requested"]) != reg["pinnedProfileSha256"] for arm in arms.values() for t in arm):
        causes.add("profile-mismatch")
    registered_trials = sum(registered.values())
    rates = {arm: Fraction(sum(c["infra"] for c in counts[arm].values()), registered_trials) for arm in arms}
    if any(rate > INFRA_RATE for rate in rates.values()):
        causes.add("infra-arm-rate")
    if abs(rates["baseline"] - rates["candidate"]) > INFRA_DIFFERENCE:
        causes.add("infra-arm-difference")
    for key in registered:
        if any(key in counts[arm] and _counts(counts[arm][key], "primary", arm)[1] == 0 for arm in ("baseline", "candidate")):
            causes.add("task-without-valid-trial")
    uses, _ = ledger_uses(ledger, reg["splitManifestSha256"])
    if reg["sealSha256"] not in uses:
        causes.add("unledgered-use")
    return sorted(causes)


# --- Regression summary (contract §6) -------------------------------------------------

def _drop(base: Mapping, cand: Mapping):
    (cb, vb), (cc, vc) = _counts(base, "primary", "baseline"), _counts(cand, "primary", "candidate")
    return Fraction(cb, vb) - Fraction(cc, vc), (cb, vb), (cc, vc)


def regression_summary(counts: Mapping, keys: list[str], confirmation: Mapping, pinned: str, *,
                       profile: str, used_run_ids: Iterable[str], required: bool = True) -> dict:
    """Graded per-task regressions with confirmation trials (§6).

    Confirmation trials must be fresh (no run id seen before), on the pinned profile and
    exactly ``CONFIRM_TRIALS`` per arm. ``required`` is false only for blocked or invalid
    reports, whose confirmation trials may never have run: a flag without them is ``not-run``
    and still stands.
    """
    seen = set(used_run_ids)
    flagged, skipped = [], []
    for key in keys:
        base, cand = counts["baseline"].get(key), counts["candidate"].get(key)
        if not base or not cand or not (_counts(base, "primary", "baseline")[1] and _counts(cand, "primary", "candidate")[1]):
            skipped.append(key)
            continue
        drop, (cb, vb), (cc, vc) = _drop(base, cand)
        if drop >= SOFT_DROP:
            flagged.append({"taskKey": key, "hard": cb == vb and cc == 0, "initialDrop": str(drop)})
    flagged.sort(key=lambda f: (-Fraction(f["initialDrop"]), f["taskKey"]))
    for rank, flag in enumerate(flagged):
        if rank >= CONFIRM_TASKS:
            flag["confirmation"] = "unconfirmed"
            continue
        extra = confirmation.get(flag["taskKey"])
        _require(extra is not None or not required, "confirmation-missing", f"/confirmation/{flag['taskKey']}")
        if extra is None:
            flag["confirmation"] = "not-run"
            continue
        both = {}
        for arm in ("baseline", "candidate"):
            records = _validated(extra[arm], pinned, f"confirmation/{flag['taskKey']}/{arm}")
            ids = [a["runId"] for r in records for a in r["attempts"]]
            _require(len(records) == CONFIRM_TRIALS and all(task_key(r["taskRef"]) == flag["taskKey"]
                                                             and digest(r["requested"]) == profile for r in records)
                     and len(set(ids)) == len(ids) and seen.isdisjoint(ids),
                     "confirmation-trials", f"/confirmation/{flag['taskKey']}/{arm}")
            seen.update(ids)
            flag.setdefault("confirmationInfraErrors", {})[arm] = sum(r["outcome"] == "infra-error" for r in records)
            more = _arm_counts(records)[flag["taskKey"]]
            both[arm] = {k: counts[arm][flag["taskKey"]][k] + more[k] for k in more}
        drop = _drop(both["baseline"], both["candidate"])[0]
        flag["confirmationDrop"] = str(drop)
        flag["confirmation"] = "stands" if drop >= SOFT_DROP else "not-confirmed"
    standing = [f for f in flagged if f["confirmation"] != "not-confirmed"]
    over = flagged[CONFIRM_TASKS:]
    return {"tasks": flagged, "notSummarized": sorted(skipped),
            "hardInitialCount": sum(f["hard"] for f in flagged), "softInitialCount": len(flagged),
            "hardStandingAfterConfirmation": sum(f["hard"] for f in standing),
            "softStandingAfterConfirmation": len(standing),
            "overCap": bool(over), "unconfirmedCount": len(over)}


# --- Analysis (contract §4, §5, §7) ---------------------------------------------------

def _rows(counts, keys, analysis):
    """(lineage, candidate counts, baseline counts) per task with a valid trial in both arms."""
    rows, lineage = [], counts["_lineage"]
    for key in keys:
        cand = _counts(counts["candidate"][key], analysis, "candidate")
        base = _counts(counts["baseline"][key], analysis, "baseline")
        if cand[1] and base[1]:
            rows.append((lineage[key], cand, base))
    return rows


def _pass_k(counts, keys, ks):
    table = {}
    for arm in ("baseline", "candidate"):
        for k in ks:
            values = []
            for key in keys:
                c, n = _counts(counts[arm][key], "primary", arm)
                values.append(None if n < k else (pass_at_k(c, n, k), pass_hat_k(c, n, k)))
            present = [v for v in values if v is not None]
            entry = {"perTask": {key: None if v is None else {"passAtK": str(v[0]), "passHatK": str(v[1])}
                                 for key, v in zip(keys, values)}}
            for name, index in (("passAtK", 0), ("passHatK", 1)):
                xs = [v[index] for v in present]
                mean = sum(xs, Fraction(0)) / len(xs) if xs else None
                half = t_quantile(0.95, len(xs) - 1) * _sd(xs) / math.sqrt(len(xs)) if len(xs) >= 2 else None
                entry[name] = {"mean": None if mean is None else decimal12(mean),
                               "interval": None if half is None else [decimal12(float(mean) - half, ROUND_FLOOR),
                                                                      decimal12(float(mean) + half, ROUND_CEILING)],
                               "reason": None if half is not None else "fewer-than-2-tasks"}
            table.setdefault(arm, {})[str(k)] = entry
    return table


def analyze(registration: Mapping, baseline: Iterable[Mapping], candidate: Iterable[Mapping], *,
            split_members: Iterable[str], ledger: Iterable[Mapping], all_trials_ended: bool,
            violations: Iterable[Mapping] = (), stop: str | None = None,
            confirmation: Mapping | None = None, pinned: str = PINNED_RULE_SHA256) -> dict:
    """The regression report for one sealed registration and its two jobs (contract §5 order)."""
    members, ledger, registration = set(split_members), list(map(_exact, ledger)), _exact(registration)
    validate_registration(registration, members)
    arms = {"baseline": _validated(baseline, pinned, "baseline"), "candidate": _validated(candidate, pinned, "candidate")}
    check_seal_time(registration, arms["baseline"] + arms["candidate"])
    _require(stop is None or type(stop) is str and stop in registration["stoppingRules"], "unregistered-stop", "/stop")
    _require(all_trials_ended or stop is not None, "interim-analysis")
    violations = list(map(_exact, violations))
    for i, v in enumerate(violations):
        _require(v.get("arm") in ("baseline", "candidate") and v.get("kind") in VIOLATION_KINDS, "violation", f"/violations/{i}")
    counts = {arm: _arm_counts(records) for arm, records in arms.items()}
    counts["_lineage"] = {task_key(t["taskRef"]): t["lineage"] for t in registration["tasks"]}
    keys = [task_key(t["taskRef"]) for t in registration["tasks"]]
    causes = _validity_causes(registration, arms, counts, members, ledger)
    if stop == "infrastructure-threshold":
        causes.append("stop:infrastructure-threshold")
    informative = [k for k in keys if counts["baseline"].get(k, {}).get("pass", 0) >= 1]
    infra = {arm: {"infraTrials": sum(c["infra"] for c in counts[arm].values()),
                   "registered": sum(t["trialsPerArm"] for t in registration["tasks"])}
             for arm in arms}
    report = {"format": REPORT, "class": "regression", "registrationSha256": registration["sealSha256"],
              "baselineJob": next((t["jobId"] for t in arms["baseline"]), None),
              "candidateJob": next((t["jobId"] for t in arms["candidate"]), None),
              "causes": causes, "infrastructure": infra,
              "analysisSet": {"T": len(informative), "informative": informative,
                              "nonInformative": [k for k in keys if k not in informative],
                              "lineages": len({counts["_lineage"][k] for k in informative})},
              "passK": None, "claimText": None, "executionAuthorization": False}
    summary_args = dict(profile=registration["pinnedProfileSha256"],
                        used_run_ids=[a["runId"] for arm in arms.values() for t in arm for a in t["attempts"]])
    if violations:
        report.update(result="blocked", causes=sorted({f"violation:{v['kind']}" for v in violations}))
        return _finish(report, regression_summary(counts, informative, confirmation or {}, pinned, required=False,
                                                  **summary_args))
    if causes:
        report.update(result="invalid")
        return _finish(report, regression_summary(counts, informative, confirmation or {}, pinned, required=False,
                                                  **summary_args))
    report["passK"] = _pass_k(counts, informative or keys, registration["reportedK"])
    if (min(t["trialsPerArm"] for t in registration["tasks"]) < MIN_TRIALS or len(keys) < MIN_TASKS
            or len(informative) < MIN_TASKS):
        report.update(result="descriptive-only", causes=[], promotionEligible=False)
        return report
    rows = _rows(counts, informative, "primary")
    primary = primary_bound(rows)
    diffs = primary.pop("_diffs")
    sensitivity = {"bootstrap": bootstrap(diffs, registration["sensitivity"]["bootstrap"]["seed"]),
                   "lineage": lineage_check(rows, diffs)}
    bounds = {}
    for analysis in ("complete-case", "best"):
        other_rows = _rows(counts, informative, analysis)
        excluded = sorted(set(informative) - {k for k in informative if all(
            _counts(counts[arm][k], analysis, arm)[1] for arm in ("baseline", "candidate"))})
        if len(other_rows) < 2:
            bounds[analysis] = {"computable": False, "excluded": excluded}
            continue
        other = primary_bound(other_rows)
        bounds[analysis] = {"computable": True, "excluded": excluded,
                            **{k: other[k] for k in ("delta", "lower", "upper", "region")}}
    report.update(primary=primary, sensitivity=sensitivity, missingOutcomeBounds=bounds,
                  missingBoundsDiffer=any(b.get("region") != primary["region"] for b in bounds.values()))
    if stop is not None:
        report.update(result="inconclusive", causes=[f"stop:{stop}"])
    elif not sensitivity["lineage"]["computable"]:
        report.update(result="inconclusive", causes=["sensitivity-not-computable"])
    elif primary["region"] != sensitivity["bootstrap"]["region"] or primary["region"] != sensitivity["lineage"]["region"]:
        report.update(result="inconclusive", causes=["sensitivity-disagrees"])
    else:
        report.update(result=primary["region"], causes=[])
    if report["result"] == "noninferior":
        report["claimText"] = claim_text(registration)
    return _finish(report, regression_summary(counts, informative, confirmation or {}, pinned, **summary_args))


def claim_text(registration: Mapping) -> str:
    """The only claim a noninferior verdict supports (REQ-012)."""
    return (f"No worse than the baseline by more than δ = 0.10 on corpus {registration['corpusManifestSha256']}, "
            f"split {registration['splitManifestSha256']} and profile {registration['pinnedProfileSha256']}.")


def _finish(report: dict, summary: dict) -> dict:
    report.update(regressionSummary=summary, summarySha256=digest(summary),
                  promotionEligible=report["result"] == "noninferior")
    return report


def capability_report(registration_tasks: Iterable[Mapping], records: Iterable[Mapping], ks: Iterable[int],
                      pinned: str = PINNED_RULE_SHA256) -> dict:
    """A capability report: counts, pass@k and pass^k for one arm; never a verdict (REQ-002)."""
    tally = _arm_counts(_validated(records, pinned, "capability"))
    keys = [task_key(t["taskRef"]) for t in registration_tasks]
    _require(all(k in tally for k in keys), "registration-mismatch")
    table = _pass_k({"baseline": tally, "candidate": tally}, keys, list(ks))["candidate"]
    return {"format": REPORT, "class": "capability", "counts": tally, "passK": table, "executionAuthorization": False}


# --- Readers (REQ-002, REQ-006, REQ-012) ----------------------------------------------

def verdict_sha256(report: Mapping) -> str:
    return digest(report)


def check_promotion_evidence(report: Mapping) -> None:
    report = _exact(report)
    _require(report.get("class") == "regression" and report.get("result") in VERDICTS, "no regression verdict")
    _require(report["promotionEligible"] is True and report["result"] == "noninferior", "not-noninferior")


def check_acknowledgement(report: Mapping, ack: Mapping) -> None:
    """A SPEC-085 move to candidate: the acknowledgement must cite the current report and summary."""
    report, ack = _exact(report), _exact(ack)
    check_promotion_evidence(report)
    _require(ack.get("format") == ACKNOWLEDGEMENT and ack.get("executionAuthorization") is False, "acknowledgement")
    _require(ack["registrationSha256"] == report["registrationSha256"] and ack["verdictSha256"] == verdict_sha256(report)
             and ack["summarySha256"] == report["summarySha256"] == digest(report["regressionSummary"]),
             "stale-acknowledgement")
    _require(ack["hardStandingAfterConfirmation"] == report["regressionSummary"]["hardStandingAfterConfirmation"],
             "hard-count-mismatch")


def check_superiority_claim(report: Mapping) -> NoReturn:
    """Refuse a superiority or utility claim drafted from a regression report (REQ-012).

    The refusal carries the report's bounded claim text as ``claimText`` to show instead.
    """
    lineages = report["analysisSet"]["lineages"]
    code = "superiority-below-d3" if lineages < D3_LINEAGES else "superiority-not-granted"
    error = RegressionError(code, "/analysisSet/lineages")
    error.claimText = report.get("claimText")
    raise error
