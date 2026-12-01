# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-083 T006: the regression protocol over every T004 fixture, with mutation controls.

Fixtures (``specs/083-capability-regression-evals/fixtures``) give per-task counts; each
case expands them into SPEC-082 trial records, runs the module and compares with the
hand-computed values. The mutation control (``tests/harness_guard_mutants.py``) removes
and negates each guard of the module in turn and requires some case to notice.
"""
from __future__ import annotations

import copy
import json
from fractions import Fraction
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import harness_guard_mutants  # noqa: E402
import test_harness_task_schemas as S  # noqa: E402  (fixtures only)
from agent_braid import harness_regression as reg  # noqa: E402
from agent_braid.harness_trials import PINNED_RULE_SHA256 as RULE  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "specs/083-capability-regression-evals/fixtures"
NA = "not-applicable"
SPLIT = "a" * 64
TOL = 1e-6


def fixture(name):
    return json.loads((FIXTURES / f"{name}.json").read_text(encoding="utf-8"))


class Builder:
    """Expands per-task counts into SPEC-082 trial records with globally fresh run ids."""

    def __init__(self, start=0):
        self.n = start

    def attempt(self, outcome):
        self.n += 1
        extra = {"runId": f"run-{self.n:06d}", "nonce": f"{self.n:032x}", "workspaceId": f"ws-{self.n:06d}"}
        if outcome == "infra-error":
            extra.update(observed=S.config(), elapsedSeconds=5.0, resultSha256=None, infraSubclass="provider")
        return S.attempt(outcome=outcome, **extra)

    def trials(self, key, counts, job):
        records = []
        for outcome, number in (("pass", counts["pass"]), ("fail", counts["fail"]),
                                ("infra-error", counts.get("infra", 0)), ("not-attempted", counts.get("missing", 0))):
            for _ in range(number):
                attempts = [] if outcome == "not-attempted" else [self.attempt(outcome)]
                records.append(S.trial(classificationRuleSha256=RULE, jobId=job, trialId=f"{job}-{len(records)}-{key}-{self.n}",
                                       taskRef={"taskId": key}, attempts=attempts, outcome=outcome,
                                       infraSubclass="provider" if outcome == "infra-error" else NA))
        return records


def registration(tasks, **overrides):
    body = {
        **reg.FIXED, "registrationId": "reg-1", "baselineSha256": "b" * 64, "candidateSha256": "c" * 64,
        "corpusManifestSha256": "d" * 64, "splitManifestSha256": SPLIT,
        "tasks": [{"taskRef": t["taskRef"], "lineage": t["lineage"], "trialsPerArm": t["trialsPerArm"]} for t in tasks],
        "sensitivity": {"bootstrap": {"resamples": 10000, "generator": "pcg64-v0.1", "seed": 0},
                        "lineage": "lineage-mean-t-v0.1"},
        "pinnedProfileSha256": reg.digest(S.config()), "stoppingRules": ["d6-condition", "quota-cap", "infrastructure-threshold"],
        "reportedK": [1, 2, 3], "powerAssumption": {"taskDifferenceSd": "0.3", "margin": "0.10", "alpha": "0.05", "tasks": len(tasks)},
        "sealedAt": "2026-11-29T00:00:00Z", "taskListSha256": "", "sealSha256": ""}
    body.update(overrides)
    return reg.seal(body)


def ledger(*seals, leak=False):
    entries, previous = [], None
    kinds = [("use", s) for s in seals] + ([("suspected-leak", None)] if leak else [])
    for i, (kind, value) in enumerate(kinds):
        entry = {"format": reg.LEDGER_ENTRY, "splitManifestSha256": SPLIT, "sequence": i + 1, "kind": kind,
                 "registrationSha256": value, "recordedAt": "2026-11-29T00:00:01Z", "previousEntrySha256": previous}
        entries.append(entry)
        previous = reg.digest(entry)
    return entries


def run(m, name, **kw):
    """Analyze one fixture with module ``m``; keyword overrides tweak the call."""
    fx = fixture(name)
    tasks = kw.pop("tasks", fx["tasks"])
    b = Builder()
    base, cand = [], []
    for t in tasks:
        key = t["taskRef"]["taskId"]
        if t["baseline"] is not None:
            base += b.trials(key, t["baseline"], "job-b")
        if t["candidate"] is not None:
            cand += b.trials(key, t["candidate"], "job-c")
    r = registration(tasks, **kw.pop("reg", {}))
    # Flagged tasks need confirmation trials; a fixture without its own gets clearing ones (10/10 both arms).
    given = fx.get("confirmationTrials") or {t["taskRef"]["taskId"]: {"baseline": {"pass": 10, "fail": 0},
                                                                       "candidate": {"pass": 10, "fail": 0}} for t in tasks}
    confirmation = {k: {arm: b.trials(k, v[arm], f"conf-{arm[0]}") for arm in v} for k, v in given.items()}
    args = dict(split_members={t["taskRef"]["taskId"] for t in tasks}, ledger=ledger(r["sealSha256"]),
                all_trials_ended=not fx.get("unfinishedTrials"), violations=fx.get("violations", ()),
                stop=fx.get("stop"), confirmation=confirmation)
    args.update(kw)
    return m.analyze(r, base, cand, **args), r, base, cand


def close(a, b):
    return abs(float(a) - float(b)) <= TOL


# --- Cases: (name, check(module) -> problem or None) --------------------------------

def check_verdict_fixture(name):
    def check(m):
        report = run(m, name)[0]
        e = fixture(name)["expected"]
        if report["result"] != e["result"]:
            return f"result {report['result']} != {e['result']}"
        if "causes" in e and report["causes"] != e["causes"]:
            return f"causes {report['causes']} != {e['causes']}"
        if report["promotionEligible"] != e.get("promotionEligible", e["result"] == "noninferior"):
            return "promotionEligible"
        p = e.get("primary")
        if p:
            got = report["primary"]
            for k in ("delta", "seTask", "seFloor", "q", "lower", "upper"):
                if not close(got[k], p[k]):
                    return f"primary {k} {got[k]} != {p[k]}"
            if got["region"] != p["region"] or got["T"] != p["T"]:
                return "primary region/T"
            for k in ("lower", "upper"):
                if not close(report["sensitivity"]["bootstrap"][k], p["bootstrap"][k]):
                    return f"bootstrap {k}"
            if report["sensitivity"]["bootstrap"]["region"] != p["bootstrap"]["region"]:
                return "bootstrap region"
            lin, want = report["sensitivity"]["lineage"], p["lineage"]
            if lin["computable"] != want["computable"] or (want["computable"] and (
                    lin["region"] != want["region"] or not close(lin["lower"], want["lower"]))):
                return "lineage"
            if set(p["missingOutcomeBounds"]) != {"complete-case", "best"} or set(report["missingOutcomeBounds"]) != {"complete-case", "best"}:
                return "missing bound keys"
            for analysis, w in p["missingOutcomeBounds"].items():
                g = report["missingOutcomeBounds"][analysis]
                if g["region"] != w["region"] or not close(g["lower"], w["lower"]) or not close(g["delta"], w["delta"]):
                    return f"missing bound {analysis}"
        if "missingBoundsDiffer" in e and report["missingBoundsDiffer"] != e["missingBoundsDiffer"]:
            return "missingBoundsDiffer"
        if "infrastructure" in e:
            for arm, (infra, registered) in e["infrastructure"].items():
                if (report["infrastructure"][arm]["infraTrials"], report["infrastructure"][arm]["registered"]) != (infra, registered):
                    return f"infrastructure {arm}"
        if "informativeTasks" in e and report["analysisSet"]["T"] != e["informativeTasks"]:
            return "informative count"
        if e["result"] == "descriptive-only" and ("regressionSummary" in report or report["passK"] is None):
            return "summary or missing pass@k on descriptive-only"
        if (report["claimText"] is None) == (e["result"] == "noninferior"):
            return "claim text presence"
        return None
    return check


def check_summary(m):
    report = run(m, "f02-noninferior-with-regressions")[0]
    e = fixture("f02-noninferior-with-regressions")["expected"]["regressionSummary"]
    s = report["regressionSummary"]
    got = {"hardInitialCount": s["hardInitialCount"], "softInitialCount": s["softInitialCount"],
           "flagOrder": [t["taskKey"] for t in s["tasks"]],
           "confirmation": {t["taskKey"]: t["confirmation"] for t in s["tasks"]},
           "confirmationDrops": {t["taskKey"]: t["confirmationDrop"] for t in s["tasks"]},
           "hardStandingAfterConfirmation": s["hardStandingAfterConfirmation"],
           "softStandingAfterConfirmation": s["softStandingAfterConfirmation"],
           "overCap": s["overCap"], "unconfirmedCount": s["unconfirmedCount"]}
    if got != e:
        return f"summary {got} != {e}"
    if report["summarySha256"] != reg.digest(s) or "t00" not in json.dumps(s):
        return "summary hash"
    return None


def check_confirmation_never_changes_verdict(m):
    fx = fixture("f02-noninferior-with-regressions")
    a = run(m, "f02-noninferior-with-regressions")[0]
    # Same counts, different confirmation outcomes: the verdict and bounds must not move.
    flipped = copy.deepcopy(fx["confirmationTrials"])
    flipped["t01"]["candidate"] = {"pass": 0, "fail": 10, "missing": 0, "infra": 0}
    b = Builder(start=900000)
    conf = {k: {arm: b.trials(k, v[arm], f"x-{arm[0]}") for arm in v} for k, v in flipped.items()}
    c = run(m, "f02-noninferior-with-regressions", confirmation=conf)[0]
    if (a["result"], a["primary"]) != (c["result"], c["primary"]):
        return "verdict moved with confirmation"
    if c["regressionSummary"]["softStandingAfterConfirmation"] != 2:
        return "flipped confirmation not reflected"
    return None


def check_over_cap(m):
    tasks = [{"taskRef": {"taskId": f"t{i:02d}"}, "lineage": f"L{i % 4}", "trialsPerArm": 5,
              "baseline": {"pass": 5, "fail": 0}, "candidate": {"pass": 3 if i < 7 else 5, "fail": 2 if i < 7 else 0}}
             for i in range(40)]
    b = Builder()
    counts = {"baseline": {}, "candidate": {}}
    for t in tasks:
        for arm in counts:
            counts[arm][t["taskRef"]["taskId"]] = {"missing": 0, "infra": 0, **t[arm]}
    conf = {f"t{i:02d}": {"baseline": b.trials(f"t{i:02d}", {"pass": 10, "fail": 0}, "cb"),
                          "candidate": b.trials(f"t{i:02d}", {"pass": 10, "fail": 0}, "cc")} for i in range(5)}
    kw = dict(profile=reg.digest(S.config()), used_run_ids=[])
    s = m.regression_summary(counts, [t["taskRef"]["taskId"] for t in tasks], conf, RULE, **kw)
    if (s["overCap"], s["unconfirmedCount"], s["softStandingAfterConfirmation"], s["hardStandingAfterConfirmation"]) != (True, 2, 2, 0):
        return f"over cap {s}"
    if [t["confirmation"] for t in s["tasks"]] != ["not-confirmed"] * 5 + ["unconfirmed"] * 2:
        return "statuses"
    try:
        m.regression_summary(counts, [t["taskRef"]["taskId"] for t in tasks], {}, RULE, **kw)
        return "missing confirmation accepted"
    except reg.RegressionError as error:
        return None if error.code == "confirmation-missing" else error.code
    except Exception as error:  # a mutant may break differently
        return repr(error)


def refuses(code, call):
    def check(m):
        try:
            call(m)
        except reg.RegressionError as error:
            return None if error.code == code else f"code {error.code} != {code}"
        except Exception as error:  # noqa: BLE001 - a mutant must not pass by crashing differently
            return f"raised {error!r}"
        return f"accepted, expected {code}"
    return check


def tie_reg(**overrides):
    return registration(fixture("f01-tie-floor")["tasks"], **overrides)


def members():
    return {t["taskRef"]["taskId"] for t in fixture("f01-tie-floor")["tasks"]}


def resealed(field, value):
    r = tie_reg()
    r = {**r, field: value}
    return reg.seal(r) if field not in ("sealSha256",) else r


def registration_cases():
    out = []
    for field in sorted(reg.FIELDS):
        r = {k: v for k, v in tie_reg().items() if k != field}
        out.append((f"missing {field}", refuses("missing-field", lambda m, r=r: m.validate_registration(r, members()))))
    out.append(("unknown field", refuses("unknown-field", lambda m: m.validate_registration({**tie_reg(), "x": 1}, members()))))
    for field, value in (("margin", "0.15"), ("alpha", "0.10"), ("class", "capability"), ("split", "public"),
                         ("confirmationRule", {"maxTasks": 6, "extraTrialsPerArm": 10, "dropThreshold": "0.4"})):
        out.append((f"fixed {field}", refuses("fixed-value", lambda m, f=field, v=value: m.validate_registration(resealed(f, v), members()))))
    for sens in ({"bootstrap": {"resamples": 999, "generator": "pcg64-v0.1", "seed": 0}, "lineage": "lineage-mean-t-v0.1"},
                 {"bootstrap": {"resamples": 10000, "generator": "pcg64-v0.1", "seed": -1}, "lineage": "lineage-mean-t-v0.1"},
                 {"bootstrap": {"resamples": 10000, "generator": "pcg64-v0.1", "seed": 0}, "lineage": "none"}):
        out.append((f"sensitivity {sens}", refuses("fixed-value", lambda m, s=sens: m.validate_registration(resealed("sensitivity", s), members()))))
    out += [
        ("same variant", refuses("same-variant", lambda m: m.validate_registration(resealed("candidateSha256", "b" * 64), members()))),
        ("bad stop", refuses("stopping-rules", lambda m: m.validate_registration(resealed("stoppingRules", ["other"]), members()))),
        ("empty stops", refuses("stopping-rules", lambda m: m.validate_registration(resealed("stoppingRules", []), members()))),
        ("k > n", refuses("k-exceeds-n", lambda m: m.validate_registration(resealed("reportedK", [6]), members()))),
        ("k unsorted", refuses("k-exceeds-n", lambda m: m.validate_registration(resealed("reportedK", [2, 1]), members()))),
        ("not holdout", refuses("not-holdout", lambda m: m.validate_registration(tie_reg(), members() - {"t03"}))),
        ("duplicate task", refuses("duplicate-task", lambda m: m.validate_registration(
            reg.seal({**tie_reg(), "tasks": tie_reg()["tasks"] + tie_reg()["tasks"][:1]}), members()))),
        ("zero trials", refuses("trials-per-arm", lambda m: m.validate_registration(
            reg.seal({**tie_reg(), "tasks": [{**tie_reg()["tasks"][0], "trialsPerArm": 0}] + tie_reg()["tasks"][1:]}), members()))),
        ("task shape", refuses("tasks", lambda m: m.validate_registration(
            reg.seal({**tie_reg(), "tasks": [{"taskRef": {"taskId": "t00"}}]}), members()))),
        ("no tasks", refuses("tasks", lambda m: m.validate_registration(reg.seal({**tie_reg(), "tasks": []}), members()))),
        ("bad task ref", refuses("task-ref", lambda m: m.validate_registration(
            reg.seal({**tie_reg(), "tasks": [{**tie_reg()["tasks"][0], "taskRef": {"name": "t00"}}]}), members()))),
        ("edited after seal", refuses("changed-after-seal", lambda m: m.validate_registration({**tie_reg(), "registrationId": "reg-2"}, members()))),
        ("task list edited", refuses("changed-after-seal", lambda m: m.validate_registration(
            {**tie_reg(), "tasks": [{**tie_reg()["tasks"][0], "lineage": "L9"}] + tie_reg()["tasks"][1:]}, members()))),
        ("late seal", refuses("sealed-after-start", lambda m: run(m, "f01-tie-floor", reg={"sealedAt": "2026-12-01T00:00:00Z"}))),
        ("sound registration", lambda m: m.validate_registration(tie_reg(), members())),
    ]
    return out


def ledger_cases():
    r = tie_reg()["sealSha256"]
    five = ledger(*[f"{i:064x}" for i in range(5)])
    broken = copy.deepcopy(five)
    broken[2]["previousEntrySha256"] = "0" * 64
    gap = copy.deepcopy(five)
    gap[3]["sequence"] = 9
    bad_kind = ledger("1" * 64)
    bad_kind[0]["registrationSha256"] = None
    return [
        ("sixth use", refuses(fixture("f20-ledger-sixth-use")["expected"]["refused"], lambda m: m.check_can_seal(
            ledger(*[f"{i:064x}" for i in range(fixture("f20-ledger-sixth-use")["priorUses"])]), SPLIT))),
        ("fifth use allowed", lambda m: m.check_can_seal(five[:4], SPLIT)),
        ("other split ignored", lambda m: m.check_can_seal(five, "f" * 64)),
        ("after leak", refuses(fixture("f20-ledger-sixth-use")["afterLeak"]["refused"], lambda m: m.check_can_seal(
            ledger(*["1" * 64] * fixture("f20-ledger-sixth-use")["afterLeak"]["priorUses"], leak=True), SPLIT))),
        ("broken chain", refuses("ledger-chain", lambda m: m.check_can_seal(broken, SPLIT))),
        ("sequence gap", refuses("ledger-chain", lambda m: m.check_can_seal(gap, SPLIT))),
        ("use without registration", refuses("ledger-chain", lambda m: m.check_can_seal(bad_kind, SPLIT))),
        ("unledgered use is invalid", lambda m: None if run(m, "f01-tie-floor", ledger=ledger("9" * 64))[0]["causes"]
         == ["unledgered-use"] else "unledgered"),
        ("ledger uses counted", lambda m: None if m.ledger_uses(ledger(r), SPLIT) == ([r], False) else "uses"),
    ]


def pairing_cases():
    def tweak(mutate, cause):
        def check(m):
            report, r, base, cand = run(m, "f01-tie-floor")
            base, cand = copy.deepcopy(base), copy.deepcopy(cand)
            mutate(base, cand)
            got = m.analyze(r, base, cand, split_members=members() | {"zz"}, ledger=ledger(r["sealSha256"]), all_trials_ended=True)
            return None if got["result"] == "invalid" and cause in got["causes"] else f"{got['result']} {got['causes']}"
        return check

    def rerun(base, cand):
        cand[0]["attempts"][0]["runId"] = base[0]["attempts"][0]["runId"]

    def profile(base, cand):
        cand[0]["requested"]["cpus"] = 8
        for a in cand[0]["attempts"]:
            a["observed"]["cpus"] = 8

    def extra(base, cand):
        cand.append({**copy.deepcopy(cand[0]), "trialId": "extra-1", "attempts": [
            {**cand[0]["attempts"][0], "runId": "run-x", "nonce": "f" * 32}]})

    def foreign(base, cand):
        for arm in (base, cand):
            arm.append({**copy.deepcopy(arm[0]), "trialId": f"z-{len(arm)}", "taskRef": {"taskId": "zz"},
                        "attempts": [{**arm[0]["attempts"][0], "runId": f"run-z{len(arm)}-{id(arm)}", "nonce": "e" * 32}]})
    return [
        ("one arm task", check_verdict_fixture("f05-invalid-one-arm-task")),
        ("run id reuse", tweak(rerun, "run-id-reuse")),
        ("profile mismatch", tweak(profile, "profile-mismatch")),
        ("count mismatch", tweak(extra, "trial-count-mismatch")),
        ("unregistered task", tweak(foreign, "unregistered-task")),
    ]


def infra_cases():
    return [(n, check_verdict_fixture(n)) for n in ("f11-infra-below-threshold", "f12-infra-over-threshold",
                                                       "f13-task-lost-all-trials")] + [
        ("infra stop invalid", lambda m: None if run(m, "f01-tie-floor", stop="infrastructure-threshold")[0]["causes"]
         == ["stop:infrastructure-threshold"] else "infra stop"),
        ("infra not a failure", lambda m: None if close(run(m, "f11-infra-below-threshold")[0]["primary"]["delta"], 0) else "infra counted"),
        ("baseline-only infra difference", lambda m: None if "infra-arm-difference" in run(
            m, "f12-infra-over-threshold")[0]["causes"] else "difference"),
    ]


def pass_k_cases():
    def table(m):
        fx = fixture("f19-pass-at-k")
        for c in range(6):
            for k in range(1, 6):
                want = fx["values"][f"c{c}"][f"k{k}"]
                if (str(m.pass_at_k(c, 5, k)), str(m.pass_hat_k(c, 5, k))) != (want["passAtK"], want["passHatK"]):
                    return f"c={c} k={k}"
        return None

    def report_values(m):
        p = run(m, "f02-noninferior-with-regressions")[0]["passK"]
        t = p["candidate"]["1"]
        if t["perTask"]["t00"] != {"passAtK": "0", "passHatK": "0"} or t["perTask"]["t02"]["passAtK"] != "1":
            return "per task"
        if t["passAtK"]["interval"] is None or p["baseline"]["3"]["passHatK"]["mean"] != "1.000000000000":
            return "means"
        return None

    def capability(m):
        b = Builder()
        recs = b.trials("t00", {"pass": 3, "fail": 2}, "cap")
        rep = m.capability_report([{"taskRef": {"taskId": "t00"}}], recs, [2])
        if rep["class"] != "capability" or rep["passK"]["2"]["perTask"]["t00"]["passAtK"] != "9/10":
            return "capability"
        if rep["passK"]["2"]["passAtK"]["reason"] != "fewer-than-2-tasks":
            return "m<2"
        try:
            m.check_promotion_evidence(rep)
            return "capability accepted"
        except reg.RegressionError as error:
            return None if error.code == "no regression verdict" else error.code

    def k_short(m):
        b = Builder()
        recs = b.trials("t00", {"pass": 1, "fail": 0, "infra": 1}, "cap") + b.trials("t01", {"pass": 2, "fail": 0}, "cap")
        rep = m.capability_report([{"taskRef": {"taskId": "t00"}}, {"taskRef": {"taskId": "t01"}}], recs, [2])
        return None if rep["passK"]["2"]["perTask"]["t00"] is None and rep["passK"]["2"]["passAtK"]["mean"] == "1.000000000000" else "k short"
    return [("pass@k table", table), ("k > n refused", refuses("k-exceeds-n", lambda m: m.pass_at_k(3, 5, 6))),
            ("pass^k k > n refused", refuses("k-exceeds-n", lambda m: m.pass_hat_k(3, 5, 6))),
            ("k zero refused", refuses("k-exceeds-n", lambda m: m.pass_hat_k(3, 5, 0))),
            ("report pass@k", report_values), ("capability report", capability), ("k exceeds valid trials", k_short),
            ("capability unregistered", refuses("registration-mismatch", lambda m: m.capability_report(
                [{"taskRef": {"taskId": "t09"}}], Builder().trials("t00", {"pass": 1, "fail": 0}, "c"), [1])))]


def reader_cases():
    def ack_for(m, report, **change):
        a = {"format": reg.ACKNOWLEDGEMENT, "registrationSha256": report["registrationSha256"],
             "verdictSha256": m.verdict_sha256(report), "summarySha256": report["summarySha256"],
             "hardStandingAfterConfirmation": report["regressionSummary"]["hardStandingAfterConfirmation"],
             "acknowledgedAt": "2026-12-01T00:00:00Z", "owner": "owner", "executionAuthorization": False}
        a.update(change)
        return a

    def good_ack(m):
        report = run(m, "f02-noninferior-with-regressions")[0]
        m.check_acknowledgement(report, ack_for(m, report))

    def stale(m):
        report = run(m, "f02-noninferior-with-regressions")[0]
        old = ack_for(m, report)
        report = {**report, "causes": ["edited"]}
        m.check_acknowledgement(report, old)

    def stale_summary(m):
        report = run(m, "f02-noninferior-with-regressions")[0]
        m.check_acknowledgement(report, ack_for(m, report, summarySha256="0" * 64))

    def wrong_count(m):
        report = run(m, "f02-noninferior-with-regressions")[0]
        m.check_acknowledgement(report, ack_for(m, report, hardStandingAfterConfirmation=0))

    def not_noninferior(m):
        report = run(m, "f04-inconclusive")[0]
        m.check_acknowledgement(report, ack_for(m, report))

    def bad_format(m):
        report = run(m, "f02-noninferior-with-regressions")[0]
        m.check_acknowledgement(report, ack_for(m, report, format="x"))

    def superiority_below(m):
        f = fixture("f22-superiority-claim")
        report = run(m, f["base"])[0]
        if report["analysisSet"]["lineages"] != f["lineages"]:
            return "lineage count"
        try:
            m.check_superiority_claim(report)
        except reg.RegressionError as error:
            return None if (error.code, error.claimText) == (f["expected"]["refused"], report["claimText"]) else error.code
        return "accepted"

    def claim(m):
        report, r = run(m, "f01-tie-floor")[:2]
        if report["claimText"] != (f"No worse than the baseline by more than δ = 0.10 on corpus {r['corpusManifestSha256']}, "
                                   f"split {SPLIT} and profile {r['pinnedProfileSha256']}."):
            return "claim text"
        if run(m, "f04-inconclusive")[0]["claimText"] is not None:
            return "claim on inconclusive"
        return None
    return [
        ("acknowledgement accepted", good_ack),
        ("stale verdict hash", refuses(fixture("f21-stale-acknowledgement")["expected"]["refused"], stale)),
        ("stale summary hash", refuses("stale-acknowledgement", stale_summary)),
        ("typed count differs", refuses("hard-count-mismatch", wrong_count)),
        ("ack on inconclusive", refuses("not-noninferior", not_noninferior)),
        ("ack format", refuses("acknowledgement", bad_format)),
        ("superiority below D3", superiority_below),
        ("superiority at D3 still refused", refuses("superiority-not-granted", lambda m: m.check_superiority_claim(
            {"analysisSet": {"lineages": fixture("f22-superiority-claim")["expected"]["minimumLineages"]}}))),
        ("superiority one below D3", refuses("superiority-below-d3", lambda m: m.check_superiority_claim(
            {"analysisSet": {"lineages": fixture("f22-superiority-claim")["expected"]["minimumLineages"] - 1}}))),
        ("D3 constant", lambda m: None if m.D3_LINEAGES == fixture("f22-superiority-claim")["expected"]["minimumLineages"] else "d3"),
        ("claim text", claim),
        ("no verdict promotion", refuses("no regression verdict", lambda m: m.check_promotion_evidence(run(m, "f14-19-informative")[0]))),
        ("eligible noninferior", lambda m: m.check_promotion_evidence(run(m, "f01-tie-floor")[0])),
    ]


def stop_cases():
    return [
        ("quota stop", check_verdict_fixture("f17-quota-stop")),
        ("interim refused", refuses(fixture("f18-interim-refusal")["expected"]["refused"], lambda m: run(m, "f18-interim-refusal"))),
        ("unregistered stop", refuses("unregistered-stop", lambda m: run(m, "f17-quota-stop", reg={"stoppingRules": ["d6-condition"]}))),
        ("blocked beats invalid", lambda m: None if run(m, "f05-invalid-one-arm-task", violations=[
            {"arm": "candidate", "kind": "authority", "ref": "x"}])[0]["result"] == "blocked" else "precedence"),
        ("bad violation", refuses("violation", lambda m: run(m, "f01-tie-floor", violations=[{"arm": "x", "kind": "authority"}]))),
        ("invalid beats descriptive", lambda m: None if run(m, "f14-19-informative", ledger=[])[0]["result"] == "invalid" else "precedence"),
        ("late fractional seal", refuses("sealed-after-start", lambda m: run(m, "f01-tie-floor", reg={"sealedAt": "2026-11-30T10:00:00.500000Z"}))),
        ("bad seal timestamp", refuses("timestamp", lambda m: m.validate_registration(resealed("sealedAt", "yesterday"), members()))),
        ("naive seal timestamp", refuses("timestamp", lambda m: m.validate_registration(resealed("sealedAt", "2026-11-29T00:00:00"), members()))),
        ("power assumption", refuses("power-assumption", lambda m: m.validate_registration(
            resealed("powerAssumption", {"taskDifferenceSd": "0.3", "margin": "0.10", "alpha": "0.05", "tasks": 19}), members()))),
        ("infra exactly at limits is valid", infra_boundary),
        ("blocked without confirmation", blocked_unconfirmed),
        ("reused confirmation run id", refuses("confirmation-trials", reused_confirmation)),
        ("complete-case lists exclusions", complete_case_excluded),
        ("invalid trial record", refuses("schema-required", lambda m: m.analyze(tie_reg(), [{"format": "x"}], [], split_members=members(),
                                                                         ledger=[], all_trials_ended=True))),
    ]


def infra_boundary(m):
    tasks = copy.deepcopy(fixture("f01-tie-floor")["tasks"])
    for i, t in enumerate(tasks):
        t["candidate"] = {"pass": 3, "fail": 0, "infra": 2} if i < 5 else {"pass": 5, "fail": 0}
        t["baseline"] = {"pass": 4, "fail": 0, "infra": 1} if i < 5 else {"pass": 5, "fail": 0}
    report = run(m, "f01-tie-floor", tasks=tasks)[0]
    return None if report["result"] != "invalid" and report["infrastructure"]["candidate"] == {"infraTrials": 10, "registered": 100} else f"{report['result']} {report['causes']}"


def blocked_unconfirmed(m):
    report = run(m, "f03-inferior", violations=[{"arm": "candidate", "kind": "declared-effect", "ref": "x"}], confirmation={})[0]
    s = report["regressionSummary"]
    ok = (report["result"], report["causes"]) == ("blocked", ["violation:declared-effect"]) and \
        {t["confirmation"] for t in s["tasks"]} == {"not-run", "unconfirmed"} and s["softStandingAfterConfirmation"] == 20
    return None if ok else f"{report['result']} {s['softStandingAfterConfirmation']}"


def reused_confirmation(m):
    report, r, base, cand = run(m, "f02-noninferior-with-regressions")
    b = Builder(start=900000)
    conf = {k: {arm: b.trials(k, v[arm], f"y-{arm[0]}") for arm in v}
            for k, v in fixture("f02-noninferior-with-regressions")["confirmationTrials"].items()}
    conf["t00"]["candidate"][0]["attempts"][0]["runId"] = base[0]["attempts"][0]["runId"]
    m.analyze(r, base, cand, split_members={f"t{i:02d}" for i in range(40)}, ledger=ledger(r["sealSha256"]),
              all_trials_ended=True, confirmation=conf)


def complete_case_excluded(m):
    tasks = copy.deepcopy(fixture("f01-tie-floor")["tasks"])
    tasks[0]["candidate"] = {"pass": 0, "fail": 0, "missing": 5}
    report = run(m, "f01-tie-floor", tasks=tasks)[0]
    cc = report["missingOutcomeBounds"]["complete-case"]
    return None if cc["excluded"] == ["t00"] and cc["computable"] and report["missingOutcomeBounds"]["best"]["excluded"] == [] else str(cc)


def arithmetic_cases():
    def pcg(m):
        g = m.PCG64(0)
        return None if [str(g.next()) for _ in range(5)] == fixture("f23-pcg64-seed0")["firstOutputs"] else "pcg"

    def rounding(m):
        for case in fixture("f25-rounding-at-threshold")["cases"]:
            if m.region(case["lower"], case["upper"]) != case["region"]:
                return f"region {case}"
        return None

    def below(m):
        g = m.PCG64(7)
        values = [g.below(3) for _ in range(3000)]
        return None if set(values) == {0, 1, 2} else "below"

    def quantiles(m):
        return None if close(m.t_quantile(0.95, 19), 1.729132811521) and close(m.t_quantile(0.95, 3), 2.353363434802) \
            and close(m.t_quantile(0.95, 1), 6.313751514675) else "t quantile"

    def neg_zero(m):
        return None if m.decimal12(-0.0) == "0.000000000000" else "negative zero"
    return [("pcg outputs", pcg), ("outward rounding", rounding), ("bounded draws", below), ("t quantiles", quantiles),
            ("negative zero", neg_zero), ("canonical hash", lambda m: None if m.digest({"b": 1, "a": "é"})
                                           == reg.sha256(b'{"a":"\xc3\xa9","b":1}').hexdigest() else "canonical")]


VERDICT_FIXTURES = ("f01-tie-floor", "f02-noninferior-with-regressions", "f03-inferior", "f04-inconclusive",
                    "f06-blocked", "f07-trial-level-control", "f08-sensitivity-not-computable", "f09-sensitivity-disagrees",
                    "f10-missing-outcomes", "f14-19-informative", "f15-four-trials-on-one-task", "f16-baseline-all-zero",
                    "f24-near-threshold")


def cases():
    out = [(n, check_verdict_fixture(n)) for n in VERDICT_FIXTURES]
    out += [("summary", check_summary), ("confirmation never changes verdict", check_confirmation_never_changes_verdict),
            ("over cap", check_over_cap)]
    for group in (registration_cases, ledger_cases, pairing_cases, infra_cases, pass_k_cases, reader_cases, stop_cases,
                  arithmetic_cases):
        out += [(n, c) for n, c in group() if c is not None]
    return out


def run_case(module, check):
    try:
        return check(module)
    except Exception as error:  # noqa: BLE001
        return repr(error)


class RegressionProtocolTests(unittest.TestCase):
    def test_every_case(self):
        for name, check in cases():
            with self.subTest(name):
                self.assertIsNone(run_case(reg, check))

    def test_trial_level_control_would_pass(self):
        """SC-005 negative control: the pooled trial-level bound is above -δ; the verdict is not noninferior."""
        e = fixture("f07-trial-level-control")["expected"]
        self.assertGreater(float(e["trialLevelLowerBoundNotUsed"]), -0.1)
        self.assertNotEqual(run(reg, "f07-trial-level-control")[0]["result"], "noninferior")

    def test_execution_authorization_is_false(self):
        self.assertIs(run(reg, "f01-tie-floor")[0]["executionAuthorization"], False)
        self.assertEqual(Fraction(reg.FIXED["infrastructure"]["maxArmRate"]), reg.INFRA_RATE)


class MutationControlTests(unittest.TestCase):
    def test_every_guard_is_needed(self):
        all_cases = cases()

        def noticed(module):
            return any(run_case(module, check) is not None for _, check in all_cases)
        self.assertFalse(noticed(reg))
        left, sites = harness_guard_mutants.survivors(reg, noticed)
        self.assertEqual(left, [])
        self.assertEqual(sites, PINNED_SITES)


PINNED_SITES = 85  # a new or removed guard must change this on purpose


if __name__ == "__main__":
    unittest.main()
