# SPDX-License-Identifier: AGPL-3.0-only
import json, sys, os
from ref083 import *
OUT = sys.argv[1]; os.makedirs(OUT, exist_ok=True)
def A(p, f, m=0, i=0, n=None): return {"pass": p, "fail": f, "missing": m, "infra": i}
def tasks(n, fn, lin=lambda i: f"L{i % 4 + 1}"):
    return [{"taskRef": {"taskId": f"t{i:02d}"}, "lineage": lin(i), "trialsPerArm": 5, **fn(i)} for i in range(n)]
def ba(b, c): return {"baseline": b, "candidate": c}
files = {}
def fx(name, sc, data, expected, **extra):
    files[name] = {"fixture": name, "scenarios": sc, "tasks": data, **extra, "expected": expected}
def stat(data, **kw):
    full = [dict(t, ref=t["taskRef"]["taskId"]) for t in data]
    inf = [t for t in full if t["baseline"]["pass"] >= 1]
    r = analyse(full, informative=inf)
    r["missingOutcomeBounds"] = {m: {k: analyse(full, m, informative=inf)[k] for k in ("delta", "lower", "upper", "region")}
                                 for m in ("complete-case", "best")}
    return r
def verdict(r):
    if r["region"] != r["bootstrap"]["region"] or not r["lineage"]["computable"] or r["lineage"]["region"] != r["region"]:
        return "inconclusive"
    return r["region"]

tie = tasks(20, lambda i: ba(A(5, 0), A(5, 0)))
r = stat(tie); fx("f01-tie-floor", ["SC-005"], tie, {"result": verdict(r), "promotionEligible": True, "primary": r})
ni = tasks(40, lambda i: ba(A(5, 0), A(0, 5) if i == 0 else A(3, 2) if i == 1 else A(5, 0)))
r = stat(ni)
fx("f02-noninferior-with-regressions", ["SC-006"], ni,
   {"result": verdict(r), "promotionEligible": verdict(r) == "noninferior", "primary": r,
    "regressionSummary": {"hardInitialCount": 1, "softInitialCount": 2, "flagOrder": ["t00", "t01"],
                          "confirmation": {"t00": "stands", "t01": "not-confirmed"},
                          "confirmationDrops": {"t00": "1", "t01": "2/15"},
                          "hardStandingAfterConfirmation": 1, "softStandingAfterConfirmation": 1,
                          "overCap": False, "unconfirmedCount": 0},
    "verdictUnchangedByConfirmation": True},
   confirmationTrials={"t00": ba(A(10, 0), A(0, 10)), "t01": ba(A(10, 0), A(10, 0))})
inf = tasks(20, lambda i: ba(A(5, 0), A(2, 3)))
r = stat(inf); fx("f03-inferior", ["SC-006"], inf, {"result": verdict(r), "promotionEligible": False, "primary": r})
inc = tasks(20, lambda i: ba(A(5, 0), A(4, 1) if i < 10 else A(5, 0)))
r = stat(inc); fx("f04-inconclusive", ["SC-006"], inc, {"result": verdict(r), "promotionEligible": False, "primary": r})
one = [dict(t) for t in tie]; one[3] = dict(one[3], candidate=None)
fx("f05-invalid-one-arm-task", ["SC-004", "SC-006"], one, {"result": "invalid", "causes": ["one-arm-task", "trial-count-mismatch"], "promotionEligible": False})
fx("f06-blocked", ["SC-006"], tie, {"result": "blocked", "promotionEligible": False},
   violations=[{"arm": "candidate", "kind": "containment", "ref": "fixture-violation-1"}])
ctl = tasks(20, lambda i: ba(A(5, 0), A(3, 2)) if i % 2 else ba(A(3, 2), A(5, 0)))
r = stat(ctl)
pooled = (lambda pc, pb, N: -1.6448536269514722 * math.sqrt(pc*(1-pc)/N + pb*(1-pb)/N))(0.8, 0.8, 100)
fx("f07-trial-level-control", ["SC-005"], ctl,
   {"result": verdict(r), "promotionEligible": False, "primary": r,
    "trialLevelLowerBoundNotUsed": d12(pooled, ROUND_FLOOR),
    "note": "normal approximation, pooled 80/100 per arm: a trial-level bound would exceed -0.1 (noninferior); the clustered bound does not"})
onelin = tasks(20, lambda i: ba(A(5, 0), A(5, 0)), lin=lambda i: "L1")
r = stat(onelin); fx("f08-sensitivity-not-computable", ["SC-005"], onelin,
   {"result": "inconclusive", "causes": ["sensitivity-not-computable"], "promotionEligible": False, "primary": r})
dis = tasks(40, lambda i: ba(A(5, 0), A(0, 5) if i == 0 else A(3, 2) if i == 1 else A(5, 0)), lin=lambda i: f"L{i // 10 + 1}")
r = stat(dis); fx("f09-sensitivity-disagrees", ["SC-005"], dis,
   {"result": "inconclusive", "causes": ["sensitivity-disagrees"], "promotionEligible": False, "primary": r})
miss = tasks(20, lambda i: ba(A(5, 0), A(3, 0, m=2) if i < 4 else A(5, 0)), lin=lambda i: f"L{i // 5 + 1}")
r = stat(miss); fx("f10-missing-outcomes", ["SC-009"], miss,
   {"result": verdict(r), "primary": r, "missingBoundsDiffer": r["region"] != r["missingOutcomeBounds"]["complete-case"]["region"] or r["region"] != r["missingOutcomeBounds"]["best"]["region"]})
lo = tasks(20, lambda i: ba(A(5, 0), A(4, 0, i=1) if i < 5 else A(5, 0)))
r = stat(lo); fx("f11-infra-below-threshold", ["SC-008"], lo,
   {"result": verdict(r), "primary": r, "infrastructure": {"baseline": [0, 100], "candidate": [5, 100]}})
hi = tasks(20, lambda i: ba(A(5, 0), A(4, 0, i=1) if i < 11 else A(5, 0)))
fx("f12-infra-over-threshold", ["SC-008"], hi,
   {"result": "invalid", "causes": ["infra-arm-difference", "infra-arm-rate"], "infrastructure": {"baseline": [0, 100], "candidate": [11, 100]}})
lost = tasks(20, lambda i: ba(A(5, 0), A(0, 0, i=5) if i == 0 else A(5, 0)))
fx("f13-task-lost-all-trials", ["SC-008"], lost,
   {"result": "invalid", "causes": ["task-without-valid-trial"], "infrastructure": {"baseline": [0, 100], "candidate": [5, 100]}})
fx("f14-19-informative", ["SC-010"], tasks(20, lambda i: ba(A(0, 5) if i == 0 else A(5, 0), A(5, 0))),
   {"result": "descriptive-only", "informativeTasks": 19})
four = tasks(20, lambda i: ba(A(5, 0), A(5, 0))); four[0] = dict(four[0], trialsPerArm=4, baseline=A(4, 0), candidate=A(4, 0))
fx("f15-four-trials-on-one-task", ["SC-010"], four, {"result": "descriptive-only"})
fx("f16-baseline-all-zero", ["SC-010"], tasks(20, lambda i: ba(A(0, 5), A(2, 3))),
   {"result": "descriptive-only", "informativeTasks": 0})
fx("f17-quota-stop", ["SC-011"], tie, {"result": "inconclusive", "causes": ["stop:quota-cap"]}, stop="quota-cap")
fx("f18-interim-refusal", ["SC-011"], tie, {"refused": "interim-analysis"}, unfinishedTrials=1)
pk = {f"c{c}": {f"k{k}": passk(c, 5, k) for k in range(1, 6)} for c in range(6)}
files["f19-pass-at-k"] = {"fixture": "f19-pass-at-k", "scenarios": ["SC-007"], "n": 5, "values": pk,
                          "refused": {"k": 6, "n": 5, "reason": "k-exceeds-n"}}
files["f20-ledger-sixth-use"] = {"fixture": "f20-ledger-sixth-use", "scenarios": ["SC-004"], "priorUses": 5,
                                 "expected": {"refused": "ledger-exhausted"}, "afterLeak": {"priorUses": 1, "leak": True, "refused": "ledger-leak"}}
files["f21-stale-acknowledgement"] = {"fixture": "f21-stale-acknowledgement", "scenarios": ["SC-006"], "base": "f02-noninferior-with-regressions",
                                      "acknowledgement": "cites a verdictSha256 of an earlier report", "expected": {"refused": "stale-acknowledgement"}}
files["f22-superiority-claim"] = {"fixture": "f22-superiority-claim", "scenarios": ["SC-012"], "base": "f01-tie-floor", "lineages": 4,
                                  "expected": {"refused": "superiority-below-d3", "minimumLineages": 29}}
files["f25-rounding-at-threshold"] = {"fixture": "f25-rounding-at-threshold", "scenarios": ["SC-005"],
    "cases": [{"lower": -0.0999999999995, "upper": 0.05, "roundedLower": "-0.100000000000", "region": "inconclusive"},
              {"lower": -0.25, "upper": -0.1000000000004, "roundedUpper": "-0.100000000000", "region": "inconclusive"},
              {"lower": -0.0999999999985, "upper": 0.05, "roundedLower": "-0.099999999999", "region": "noninferior"}]}
assert region(-0.0999999999995, 0.05) == "inconclusive" and region(-0.25, -0.1000000000004) == "inconclusive"
assert region(-0.0999999999985, 0.05) == "noninferior"
g = PCG(0)
files["f23-pcg64-seed0"] = {"fixture": "f23-pcg64-seed0", "scenarios": ["SC-005"], "seed": 0,
                            "firstOutputs": [str(g.next()) for _ in range(5)]}
fx("f24-near-threshold", ["SC-005"], *(lambda d: (d, {"result": verdict(stat(d)), "primary": stat(d)}))(
    tasks(43, lambda i: ba(A(5, 0), A(4, 1) if i < 11 else A(5, 0)))))
for name, body in files.items():
    e = body.get("expected", {})
    if "primary" in e and "causes" not in e and e.get("result") == "inconclusive":
        p = e["primary"]
        if not p["lineage"]["computable"]: e["causes"] = ["sensitivity-not-computable"]
        elif p["bootstrap"]["region"] != p["region"] or p["lineage"]["region"] != p["region"]: e["causes"] = ["sensitivity-disagrees"]
        else: e["causes"] = []
    if e.get("result") in ("noninferior", "inferior", "inconclusive", "invalid", "blocked", "descriptive-only"):
        e["promotionEligible"] = e["result"] == "noninferior"

    json.dump(body, open(f"{OUT}/{name}.json", "w"), indent=2, sort_keys=True); open(f"{OUT}/{name}.json", "a").write("\n")
    e = body.get("expected", {}); print(name, e.get("result") or e.get("refused"), (e.get("primary") or {}).get("lower"))
