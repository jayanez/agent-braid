# SPDX-License-Identifier: AGPL-3.0-only
"""Independent reference arithmetic for SPEC-083 fixtures (scratch; not shipped)."""
import json, math, sys
from fractions import Fraction as F
from decimal import Decimal, ROUND_FLOOR, ROUND_CEILING, ROUND_HALF_EVEN

M128 = (1 << 128) - 1
MULT = 0x2360ed051fc65da44385df649fccf645
INC = 0xda3e39cb94b95bdb4f9b1d2b2f6c0a13


class PCG:
    def __init__(self, seed):
        self.s = seed & M128
        self.s = (self.s * MULT + INC) & M128

    def next(self):
        self.s = (self.s * MULT + INC) & M128
        x = ((self.s >> 64) ^ (self.s & ((1 << 64) - 1)))
        r = self.s >> 122
        return ((x >> r) | (x << ((64 - r) % 64))) & ((1 << 64) - 1)

    def below(self, t):
        lim = (1 << 64) - ((1 << 64) % t)
        while True:
            x = self.next()
            if x < lim:
                return x % t


def betacf(a, b, x):
    qab, qap, qam = a + b, a + 1, a - 1
    c, d = 1.0, 1 - qab * x / qap
    d = 1 / d; h = d
    for m in range(1, 400):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1 + aa * d; c = 1 + aa / c; d = 1 / d; h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1 + aa * d; c = 1 + aa / c; d = 1 / d; de = d * c; h *= de
        if abs(de - 1) < 1e-16:
            break
    return h


def ibeta(a, b, x):
    if x <= 0: return 0.0
    if x >= 1: return 1.0
    lb = math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b) + a * math.log(x) + b * math.log(1 - x)
    if x < (a + 1) / (a + b + 2):
        return math.exp(lb) * betacf(a, b, x) / a
    return 1 - math.exp(lb) * betacf(b, a, 1 - x) / b


def tcdf(t, nu):
    x = nu / (nu + t * t)
    p = 0.5 * ibeta(nu / 2, 0.5, x)
    return 1 - p if t > 0 else p


def tq(p, nu):
    lo, hi = 0.0, 50.0
    while hi - lo > 1e-13:
        mid = (lo + hi) / 2
        if tcdf(mid, nu) < p: lo = mid
        else: hi = mid
    return (lo + hi) / 2


def d12(x, mode):
    return format(Decimal(repr(float(x))).quantize(Decimal("1e-12"), rounding=mode), "f").replace("-0.000000000000", "0.000000000000")


ALPHA, DELTA = 0.05, F(1, 10)


def region(L, U):
    Ld = Decimal(d12(L, ROUND_FLOOR)); Ud = Decimal(d12(U, ROUND_CEILING))
    if Ld > Decimal("-0.1"): return "noninferior"
    if Ud < Decimal("-0.1"): return "inferior"
    return "inconclusive"


def sd(xs):
    m = sum(xs, F(0)) / len(xs)
    return math.sqrt(float(sum((x - m) ** 2 for x in xs) / (len(xs) - 1)))


def counts(arm, mode, side):
    p, f, miss = arm["pass"], arm["fail"], arm.get("missing", 0)
    if mode == "primary":
        c = p + (miss if side == "b" else 0); v = p + f + miss
    elif mode == "best":
        c = p + (miss if side == "c" else 0); v = p + f + miss
    else:
        c = p; v = p + f
    return c, v


def analyse(tasks, mode="primary", seed=0, B=10000, informative=None):
    if informative is None:
        informative = [t for t in tasks if t["baseline"]["pass"] >= 1]
    rows = []
    for t in informative:
        cc, vc = counts(t["candidate"], mode, "c"); cb, vb = counts(t["baseline"], mode, "b")
        if vc == 0 or vb == 0: continue
        rows.append((t, F(cc, vc) - F(cb, vb), cc, vc, cb, vb))
    T = len(rows); ds = [r[1] for r in rows]
    delta = sum(ds, F(0)) / T
    se_task = sd(ds) / math.sqrt(T)
    j = lambda c, v: (c + 0.5) / (v + 1)
    se_floor = math.sqrt(sum(j(cc, vc) * (1 - j(cc, vc)) / vc + j(cb, vb) * (1 - j(cb, vb)) / vb
                             for _, _, cc, vc, cb, vb in rows)) / T
    se = max(se_task, se_floor); q = tq(1 - ALPHA, T - 1)
    L, U = float(delta) - q * se, float(delta) + q * se
    out = {"T": T, "delta": d12(delta, ROUND_HALF_EVEN), "seTask": d12(se_task, ROUND_HALF_EVEN),
           "seFloor": d12(se_floor, ROUND_HALF_EVEN), "q": d12(q, ROUND_HALF_EVEN),
           "lower": d12(L, ROUND_FLOOR), "upper": d12(U, ROUND_CEILING), "region": region(L, U)}
    if mode != "primary":
        return out
    g = PCG(seed); stats = []
    for _ in range(B):
        stats.append(sum(ds[g.below(T)] for _ in range(T)) / T)
    stats.sort()
    bl, bu = float(stats[math.ceil(ALPHA * B) - 1]), float(stats[math.ceil((1 - ALPHA) * B) - 1])
    out["bootstrap"] = {"lower": d12(bl, ROUND_FLOOR), "upper": d12(bu, ROUND_CEILING), "region": region(bl, bu)}
    lin = {}
    for t, d, *_ in rows: lin.setdefault(t["lineage"], []).append(d)
    if len(lin) < 2:
        out["lineage"] = {"computable": False}
    else:
        means = [sum(v, F(0)) / len(v) for v in lin.values()]; Lc = len(means)
        m = sum(means, F(0)) / Lc; s = sd(means) / math.sqrt(Lc); ql = tq(1 - ALPHA, Lc - 1)
        out["lineage"] = {"computable": True, "lineages": Lc, "delta": d12(m, ROUND_HALF_EVEN),
                          "lower": d12(float(m) - ql * s, ROUND_FLOOR), "upper": d12(float(m) + ql * s, ROUND_CEILING),
                          "region": region(float(m) - ql * s, float(m) + ql * s)}
    return out


def comb(n, k): return math.comb(n, k)


def passk(c, n, k):
    return {"passAtK": str(F(comb(n, k) - comb(n - c, k), comb(n, k))), "passHatK": str(F(comb(c, k), comb(n, k)))}


if __name__ == "__main__":
    g = PCG(0); print([hex(g.next()) for _ in range(3)])
    print(d12(tq(0.95, 19), ROUND_HALF_EVEN))
