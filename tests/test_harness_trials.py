# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-082 T014 (REQ-009 / SC-009, REQ-010 / SC-010, REQ-011 / SC-011): trial records and accounting.

Synthetic trial records only. Each case states the expected outcome or refusal code.
The mutation control (``tests/harness_guard_mutants.py``) removes each guard of the
module in turn, and negates each condition, and requires some case to notice.
"""
from __future__ import annotations

from pathlib import Path
import sys
import types
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import harness_guard_mutants  # noqa: E402
import test_harness_task_schemas as S  # noqa: E402  (fixtures only)

from agent_braid import harness_trials as trials  # noqa: E402

NA = "not-applicable"
RULE = trials.PINNED_RULE_SHA256
ISSUED = ("runId", "nonce", "workspaceId")
PROVIDER, SETUP, QUOTA = ("infra-error", "provider"), ("infra-error", "setup"), ("infra-error", "quota-stop")
# REQ-010 fields, listed here rather than read from the module so a dropped key is noticed.
CONFIG_DRIFTS = {"modelId": "other", "reasoningEffort": "low", "hostVersion": "host-9", "agentVersion": "agent-9",
                 "cpus": 4, "memoryMiB": 1, "diskMiB": 1, "timeoutSeconds": 60, "networkPolicy": "open",
                 "imageDigest": NA}
GUARD_SITES = 43  # pinned: a new or removed guard must change this on purpose


def trial(**overrides):
    return S.trial(**{"classificationRuleSha256": RULE, **overrides})


def observation(m, **overrides):
    base = dict(start_clean=True, setup_completed=True, observed=S.config(), elapsed_seconds=10.0, verdict="pass")
    return m.Observation(**{**base, **overrides})


def scored(outcome="pass", number=1, **extra):
    return S.attempt(**{"attempt": number, "runId": f"run-{number:06d}", "outcome": outcome, **extra})


def infra(number, subclass="provider", **extra):
    """An infra-error attempt whose recorded facts agree with its subclass under the frozen rule."""
    facts = {"observed": S.config(), "elapsedSeconds": 5.0}
    if subclass == "setup":
        facts = {"observed": None, "elapsedSeconds": None,
                 "startState": {"workspaceNeverUsed": False, "hostCacheEmpty": True, "sessionCacheEmpty": True}}
    elif subclass == "config-drift":
        facts = {"observed": None, "elapsedSeconds": None}
    return S.attempt(**{"attempt": number, "runId": f"run-{number:06d}", "nonce": f"{number:032x}",
                        "resultSha256": None, "outcome": "infra-error", "infraSubclass": subclass,
                        **facts, **extra})


def outcome_of(trial_id, outcome, subclass=NA, task=None):
    attempts = {"pass": [scored()], "fail": [scored("fail")], "not-attempted": [],
                "infra-error": [infra(1, subclass)]}[outcome]
    extra = {"taskRef": {"taskId": task}} if task else {}
    return trial(trialId=trial_id, attempts=attempts, outcome=outcome, infraSubclass=subclass, **extra)


def job(*outcomes):
    """A job whose task i holds trials 2i and 2i+1; outcomes are (outcome, subclass) or outcome."""
    records, tasks = [], {}
    for index, item in enumerate(outcomes):
        outcome, subclass = item if isinstance(item, tuple) else (item, NA)
        task = f"task-{index // 2}"
        records.append(outcome_of(f"t{index}", outcome, subclass, task))
        tasks.setdefault(task, []).append(f"t{index}")
    return records, tasks


def fields(result, *keys):
    return tuple(result[key] for key in keys)


def issued_ids(attempt):
    return {key: attempt[key] for key in ISSUED}


def cases():
    """(label, expected, call(module)); expected is a value, or ("refuse", code, pointer)."""
    out = []

    def add(label, expected, call):
        out.append((label, expected, call))

    req = S.config()
    # Frozen classification rule, in precedence order.
    add("clean pass", ("pass", NA), lambda m: m.classify(req, observation(m)))
    add("clean fail", ("fail", NA), lambda m: m.classify(req, observation(m, verdict="fail")))
    add("dirty start", SETUP, lambda m: m.classify(req, observation(m, start_clean=False)))
    add("setup failed", SETUP, lambda m: m.classify(req, observation(m, setup_completed=False)))
    add("setup before drift", SETUP, lambda m: m.classify(req, observation(m, setup_completed=False, observed=None)))
    add("nothing observed", ("infra-error", "config-drift"), lambda m: m.classify(req, observation(m, observed=None)))
    for key, value in CONFIG_DRIFTS.items():
        add(f"drift {key}", ("infra-error", "config-drift"),
            lambda m, k=key, v=value: m.classify(req, observation(m, observed=S.config(**{k: v}))))
    add("drift before quota", ("infra-error", "config-drift"),
        lambda m: m.classify(req, observation(m, observed=None, quota_stop=True)))
    add("quota stop", QUOTA, lambda m: m.classify(req, observation(m, quota_stop=True)))
    add("quota before provider", QUOTA, lambda m: m.classify(req, observation(m, quota_stop=True, provider_error=True)))
    add("provider", PROVIDER, lambda m: m.classify(req, observation(m, provider_error=True)))
    add("provider before crash", PROVIDER,
        lambda m: m.classify(req, observation(m, provider_error=True, runtime_crash=True)))
    add("runtime crash", ("infra-error", "runtime-crash"), lambda m: m.classify(req, observation(m, runtime_crash=True)))
    add("crash before overtime", ("infra-error", "runtime-crash"),
        lambda m: m.classify(req, observation(m, runtime_crash=True, elapsed_seconds=901.0)))
    add("overtime is a fail", ("fail", NA), lambda m: m.classify(req, observation(m, elapsed_seconds=900.5)))
    add("at the timeout is scored", ("pass", NA), lambda m: m.classify(req, observation(m, elapsed_seconds=900.0)))
    add("overtime before verifier crash", ("fail", NA),
        lambda m: m.classify(req, observation(m, elapsed_seconds=901.0, verdict=None)))
    add("verifier crash", ("infra-error", "verifier-crash"), lambda m: m.classify(req, observation(m, verdict=None)))
    add("unknown verdict", ("infra-error", "verifier-crash"), lambda m: m.classify(req, observation(m, verdict="ok")))
    add("unknown elapsed time", ("refuse", "invalid-observation", ""),
        lambda m: m.classify(req, observation(m, elapsed_seconds=None)))
    add("negative elapsed time", ("refuse", "invalid-observation", ""),
        lambda m: m.classify(req, observation(m, elapsed_seconds=-1)))
    add("defaults are no fault", ("pass", NA),
        lambda m: m.classify(req, m.Observation(True, True, S.config(), 1.0, verdict="pass")))

    # Trial accounting and validation.
    add("trial outcome: none", ("not-attempted", NA), lambda m: m.trial_outcome([]))
    add("trial outcome: rerun passes", ("pass", NA), lambda m: m.trial_outcome([infra(1), scored(number=2)]))
    add("trial outcome: all infra", SETUP, lambda m: m.trial_outcome([infra(1), infra(2), infra(3, "setup")]))
    valid = [trial(), trial(attempts=[infra(1), scored("fail", number=2)], outcome="fail"),
             trial(attempts=[infra(1), infra(2, "quota-stop"), infra(3, "setup")], outcome="infra-error",
                   infraSubclass="setup"),
             trial(attempts=[], outcome="not-attempted", taskRef={"privateCommitment": S.HEX}),
             trial(requested=S.config(imageDigest=NA), attempts=[scored(observed=S.config(imageDigest=NA))]),
             trial(attempts=[scored(elapsedSeconds=900.0)])]
    for subclass in ("provider", "quota-stop", "runtime-crash", "verifier-crash", "config-drift", "setup"):
        valid.append(trial(attempts=[infra(1, subclass)], outcome="infra-error", infraSubclass=subclass))
    for index, record in enumerate(valid):
        add(f"valid trial {index}", None, lambda m, r=record: m.validate_trial(r))
    add("schema refusal", ("refuse", "schema-unknown-key", "/score"), lambda m: m.validate_trial(trial(score=1)))
    add("rule not frozen", ("refuse", "rule-not-frozen", "/classificationRuleSha256"),
        lambda m: m.validate_trial(trial(classificationRuleSha256=S.HEX)))
    add("attempt order", ("refuse", "attempt-order", "/attempts/0/attempt"),
        lambda m: m.validate_trial(trial(attempts=[scored(number=2)])))
    add("attempt after a scored one", ("refuse", "attempt-after-outcome", "/attempts/0"),
        lambda m: m.validate_trial(trial(attempts=[scored(), infra(2)], outcome="pass")))
    add("run id reused in a trial", ("refuse", "run-id-reused", "/attempts/1/runId"),
        lambda m: m.validate_trial(trial(attempts=[infra(1), scored(number=2, runId="run-000001")])))
    add("drift scored (SC-010)", ("refuse", "drift-scored", "/attempts/0/outcome"),
        lambda m: m.validate_trial(trial(attempts=[scored(observed=S.config(modelId="other"))])))
    add("drift scored as fail", ("refuse", "drift-scored", "/attempts/0/outcome"),
        lambda m: m.validate_trial(trial(attempts=[scored("fail", observed=S.config(reasoningEffort="low"))],
                                         outcome="fail")))
    add("overtime pass", ("refuse", "overtime-pass", "/attempts/0/outcome"),
        lambda m: m.validate_trial(trial(attempts=[scored(elapsedSeconds=900.5)])))
    add("overtime fail", None,
        lambda m: m.validate_trial(trial(attempts=[scored("fail", elapsedSeconds=900.5)], outcome="fail")))
    add("outcome mismatch", ("refuse", "outcome-mismatch", "/outcome"), lambda m: m.validate_trial(trial(outcome="fail")))
    add("subclass mismatch", ("refuse", "outcome-mismatch", "/outcome"),
        lambda m: m.validate_trial(trial(attempts=[infra(1), infra(2, "setup")], outcome="infra-error",
                                         infraSubclass="provider")))
    # The subclass must agree with the recorded facts (frozen rule, rules 1, 2 and 6).
    infra_trial = lambda attempt: trial(attempts=[attempt], outcome="infra-error",  # noqa: E731
                                        infraSubclass=attempt["infraSubclass"])
    dirty = {"workspaceNeverUsed": True, "hostCacheEmpty": False, "sessionCacheEmpty": True}
    add("dirty start labelled quota stop", ("refuse", "subclass-contradicts-rule", "/attempts/0/infraSubclass"),
        lambda m: m.validate_trial(infra_trial(infra(1, "quota-stop", startState=dirty))))
    add("drift labelled provider", ("refuse", "subclass-contradicts-rule", "/attempts/0/infraSubclass"),
        lambda m: m.validate_trial(infra_trial(infra(1, "provider", observed=S.config(modelId="other")))))
    add("missing configuration labelled verifier crash",
        ("refuse", "subclass-contradicts-rule", "/attempts/0/infraSubclass"),
        lambda m: m.validate_trial(infra_trial(infra(1, "verifier-crash", observed=None))))
    add("no drift labelled config drift", ("refuse", "subclass-contradicts-rule", "/attempts/0/infraSubclass"),
        lambda m: m.validate_trial(infra_trial(infra(1, "config-drift", observed=S.config()))))
    add("overtime labelled verifier crash, then a pass",
        ("refuse", "subclass-contradicts-rule", "/attempts/0/infraSubclass"),
        lambda m: m.validate_trial(trial(attempts=[infra(1, "verifier-crash", elapsedSeconds=950.0),
                                                   scored(number=2)])))
    add("overtime with a provider error", None,
        lambda m: m.validate_trial(infra_trial(infra(1, "provider", elapsedSeconds=950.0))))
    add("setup on a clean start", None, lambda m: m.validate_trial(infra_trial(infra(1, "setup", startState={
        "workspaceNeverUsed": True, "hostCacheEmpty": True, "sessionCacheEmpty": True}))))

    # Run-id register (SC-011).
    def register_flow(m, mutate=None, starts=1):
        register = m.RunRegister(nonce=(f"{i:032x}" for i in range(1, 100)).__next__)
        records = []
        for trial_id in ("trial-1", "trial-2"):
            attempts = []
            for number in range(1, starts + 1):
                run_id, workspace_id, nonce = register.start(trial_id)
                attempts.append(scored(number=number, runId=run_id, workspaceId=workspace_id, nonce=nonce)
                                if number == starts else
                                infra(number, runId=run_id, workspaceId=workspace_id, nonce=nonce))
            records.append(trial(trialId=trial_id, attempts=attempts))
        if mutate:
            mutate(records)
        for record in records:
            register.accept(record)
        return [a["resultSha256"] for r in records for a in r["attempts"] if a["resultSha256"]]

    def fresh(m):
        register = m.RunRegister()
        issued = [register.start("a"), register.start("a"), register.start("b")]
        return [len({i[k] for i in issued}) for k in range(3)] + [all(len(i[2]) == 32 for i in issued)]

    add("two trials, identical result bytes", [S.HEX, S.HEX], lambda m: register_flow(m))
    add("rerun accepted with every issued run", [S.HEX, S.HEX], lambda m: register_flow(m, starts=2))
    add("fresh ids and nonces", [3, 3, 3, True], fresh)

    def swap(records):
        records[1]["attempts"][0]["nonce"] = records[0]["attempts"][0]["nonce"]
    add("nonce of another run", ("refuse", "nonce-mismatch", "/attempts/0/nonce"), lambda m: register_flow(m, swap))

    def foreign(records):
        records[1]["attempts"][0].update(issued_ids(records[0]["attempts"][0]))
        records.pop(0)
    add("run issued to another trial", ("refuse", "nonce-foreign", "/attempts/0/nonce"),
        lambda m: register_flow(m, foreign))

    def unissued(records):
        records[0]["attempts"][0]["runId"] = "run-999999"
    add("run id not issued", ("refuse", "run-id-not-issued", "/attempts/0/runId"), lambda m: register_flow(m, unissued))

    def workspace(records):
        records[0]["attempts"][0]["workspaceId"] = "ws-999999"
    add("workspace mismatch", ("refuse", "workspace-mismatch", "/attempts/0/workspaceId"),
        lambda m: register_flow(m, workspace))
    add("result recorded twice", ("refuse", "run-id-reused", "/attempts/0/runId"),
        lambda m: register_flow(m, lambda records: records.append(records[0])))

    def twice_in_one(records):
        records[0]["attempts"] = [infra(1) | issued_ids(records[0]["attempts"][0]),
                                  {**records[0]["attempts"][0], "attempt": 2}]
    add("run id twice in one record", ("refuse", "run-id-reused", "/attempts/1/runId"),
        lambda m: register_flow(m, twice_in_one))

    def drop_failed(records):
        records[0]["attempts"] = [{**records[0]["attempts"][1], "attempt": 1}]
    add("failed attempt dropped", ("refuse", "attempts-incomplete", "/attempts"),
        lambda m: register_flow(m, drop_failed, starts=2))

    def refused_then_retried(m):
        register = m.RunRegister()
        run_id, workspace_id, nonce = register.start("t")
        good = trial(trialId="t", attempts=[scored(runId=run_id, workspaceId=workspace_id, nonce=nonce)])
        try:
            register.accept({**good, "attempts": [{**good["attempts"][0], "nonce": "f" * 32}]})
        except m.CorpusError:
            pass
        register.accept(good)  # a refused record leaves nothing accepted
        return sorted(register.accepted)
    add("refusal accepts nothing", ["run-000001"], refused_then_retried)

    def fourth_start(m):
        register = m.RunRegister()
        for _ in range(4):
            register.start("t")
    add("at most three runs per trial", ("refuse", "too-many-attempts", ""), fourth_start)

    # Job accounting (REQ-009, OD-5).
    one = job("pass")
    add("registration: missing record", ("refuse", "registration-mismatch", ""),
        lambda m: m.summarize(one[0], {"task-0": ["t0", "t1"]}))
    add("registration: unregistered record", ("refuse", "registration-mismatch", ""),
        lambda m: m.summarize(job("pass", "pass")[0], {"task-0": ["t0"]}))
    add("registration: trial in two tasks", ("refuse", "registration-mismatch", ""),
        lambda m: m.summarize(one[0], {"task-0": ["t0"], "task-1": ["t0"]}))
    add("registration: task without trials", ("refuse", "registration-mismatch", ""),
        lambda m: m.summarize(one[0], {"task-0": ["t0"], "task-9": []}))
    add("registration: empty job", ("refuse", "registration-mismatch", ""), lambda m: m.summarize([], {}))
    add("task ids read once", "complete", lambda m: m.summarize(one[0], {"task-0": iter(["t0"])})["state"])
    add("duplicate trial", ("refuse", "duplicate-trial", "/1/trialId"),
        lambda m: m.summarize(one[0] * 2, {"task-0": ["t0"]}))
    add("record from another job", ("refuse", "mixed-jobs", "/1/jobId"),
        lambda m: m.summarize([outcome_of("t0", "pass", task="task-0"),
                               {**outcome_of("t1", "pass", task="task-0"), "jobId": "job-2"}],
                              {"task-0": ["t0", "t1"]}))
    add("record names another task", ("refuse", "task-ref-mismatch", "/0/taskRef"),
        lambda m: m.summarize([outcome_of("t0", "pass", task="task-0")], {"task-1": ["t0"]}))
    add("private task reference", "complete",
        lambda m: m.summarize([trial(trialId="t0", taskRef={"privateCommitment": S.HEX})], {S.HEX: ["t0"]})["state"])
    add("inconsistent record refused", ("refuse", "outcome-mismatch", "/0/outcome"),
        lambda m: m.summarize([{**outcome_of("t0", "infra-error", "provider", "task-0"), "outcome": "pass",
                                "infraSubclass": NA}], {"task-0": ["t0"]}))
    add("foreign rule refused", ("refuse", "rule-not-frozen", "/0/classificationRuleSha256"),
        lambda m: m.summarize([{**one[0][0], "classificationRuleSha256": S.HEX}], one[1]))
    rerun = [trial(trialId="t0", attempts=[infra(1), scored(number=2)])]
    add("rerun counts once, as a pass", ({"pass": 1, "fail": 0, "infra-error": 0, "not-attempted": 0}, [1, 1]),
        lambda m: fields(m.summarize(rerun, {"har-t001": ["t0"]}), "counts", "passRate"))
    mixed = job(*["pass"] * 6, *["fail"] * 3, PROVIDER)
    add("bounds and denominator", (9, [6, 9], [[6, 10], [7, 10]], {"provider": 1}, [1, 10]),
        lambda m: fields(m.summarize(*mixed), "agentDenominator", "passRate", "passRateBounds", "infraBySubclass",
                         "infraRate"))
    add("complete", "complete", lambda m: m.summarize(*job("pass", "fail"))["state"])
    add("over threshold is invalid", ("invalid", []),
        lambda m: fields(m.summarize(*job(*["pass"] * 7, SETUP, "pass", SETUP)), "state", "tasksLostAllTrials"))
    add("at threshold is valid", "complete", lambda m: m.summarize(*mixed)["state"])
    add("just over threshold (1 of 9)", "invalid", lambda m: m.summarize(*job(*["pass"] * 7, PROVIDER, "pass"))["state"])
    lost = job(*["pass"] * 18, PROVIDER, PROVIDER)
    add("task lost all trials", ("invalid", ["task-9"]), lambda m: fields(m.summarize(*lost), "state",
                                                                         "tasksLostAllTrials"))
    add("task keeps a trial", ("complete", []),
        lambda m: fields(m.summarize(*job(*["pass"] * 18, PROVIDER, "pass")), "state", "tasksLostAllTrials"))
    add("quota stop under threshold", "stopped",
        lambda m: m.summarize(*job(*["pass"] * 18, QUOTA, "not-attempted"))["state"])
    add("quota stop as the last trial", "stopped", lambda m: m.summarize(*job(*["pass"] * 19, QUOTA))["state"])
    add("quota stop over threshold", "invalid",
        lambda m: m.summarize(*job(*["pass"] * 15, PROVIDER, "pass", PROVIDER, QUOTA, "not-attempted"))["state"])
    add("not attempted only", "stopped", lambda m: m.summarize(*job("pass", "not-attempted"))["state"])
    add("summary authorizes nothing", False, lambda m: m.summarize(*job("pass"))["executionAuthorization"])
    return out


def run_case(module, expected, call):
    try:
        got = call(module)
    except module.CorpusError as error:
        got = ("refuse", error.code, error.pointer)
    except Exception as error:  # an unexpected exception fails the case, so the mutant is noticed
        return f"crashed with {type(error).__name__}"
    return None if got == expected else f"got {got!r}"


class TrialTests(unittest.TestCase):
    def test_rule_is_frozen(self):
        self.assertEqual(trials.CLASSIFICATION_RULE_SHA256, trials.PINNED_RULE_SHA256)
        self.assertIn("braid-harness-infra-classification/v0.1", trials.CLASSIFICATION_RULE)

    def test_constants_match_the_schema(self):
        schema = S.load(S.TRIAL)
        self.assertEqual(schema["properties"]["attempts"]["maxItems"], trials.MAX_ATTEMPTS)
        self.assertEqual(set(schema["$defs"]["configuration"]["required"]), set(trials.CONFIG_KEYS))
        self.assertEqual(set(CONFIG_DRIFTS), set(trials.CONFIG_KEYS))

    def test_cases(self):
        for label, expected, call in cases():
            with self.subTest(label):
                self.assertIsNone(run_case(trials, expected, call))


class MutationControlTests(unittest.TestCase):
    def test_every_guard_is_needed(self):
        """procedure_009/010/011 negative control: every guard mutant makes some case fail."""
        all_cases = cases()

        def noticed(module):
            return any(run_case(module, expected, call) is not None for _, expected, call in all_cases)
        self.assertFalse(noticed(trials))  # the unmutated module passes every case
        left, sites = harness_guard_mutants.survivors(trials, noticed)
        self.assertEqual(left, [])
        self.assertEqual(sites, GUARD_SITES)

# --- T015 negative controls: a synthetic job around the OD-5 threshold -----------------

FAULTS = {"setup": dict(setup_completed=False), "config-drift": dict(observed=S.config(modelId="other")),
          "quota-stop": dict(quota_stop=True), "provider": dict(provider_error=True),
          "runtime-crash": dict(runtime_crash=True), "verifier-crash": dict(verdict=None)}


def build_job(infra_errors: dict, recovered=(), quota_stop_at=None, sizes=(4, 4, 4, 4, 4), module=trials):
    """Run a synthetic job through the rule, the register, the validator and ``module.summarize``.

    Task i holds ``sizes[i]`` trials (20 by default). ``infra_errors`` maps a trial index to
    the subclass injected into all three attempts; ``recovered`` lists trials whose first
    attempt fails with a provider error and whose rerun passes; the trial at
    ``quota_stop_at`` stops on quota and later trials are not attempted. Even trials pass,
    odd ones fail, unless injected. Returns (records, summary).
    """
    total = sum(sizes)
    asked = set(infra_errors) | set(recovered)
    assert not set(infra_errors) & set(recovered) and all(0 <= i < total for i in asked)
    assert quota_stop_at is None or not {i for i in asked if i >= quota_stop_at}
    register = trials.RunRegister(nonce=(f"{i:032x}" for i in range(1, 10_000)).__next__)
    owners = [f"task-{t}" for t, size in enumerate(sizes) for _ in range(size)]
    requested = S.config()
    records, tasks = [], {}
    for index, task in enumerate(owners):
        trial_id = f"trial-{index:02d}"
        tasks.setdefault(task, []).append(trial_id)
        if quota_stop_at is not None and index > quota_stop_at:
            plan = []
        elif index == quota_stop_at:
            plan = [FAULTS["quota-stop"]]
        elif index in infra_errors:
            plan = [FAULTS[infra_errors[index]]] * trials.MAX_ATTEMPTS
        elif index in recovered:
            plan = [FAULTS["provider"], {}]
        else:
            plan = [{}]
        attempts = []
        for number, fault in enumerate(plan, start=1):
            run_id, workspace_id, nonce = register.start(trial_id)
            seen = observation(trials, **{"verdict": "pass" if index % 2 == 0 else "fail", **fault})
            outcome, subclass = trials.classify(requested, seen)
            attempts.append(S.attempt(
                attempt=number, runId=run_id, workspaceId=workspace_id, nonce=nonce, outcome=outcome,
                infraSubclass=subclass, observed=seen.observed if seen.setup_completed else None,
                elapsedSeconds=None if outcome == "infra-error" else seen.elapsed_seconds,
                resultSha256=None if outcome == "infra-error" else S.HEX))
        outcome, subclass = trials.trial_outcome(attempts)
        record = trial(trialId=trial_id, taskRef={"taskId": task}, attempts=attempts, outcome=outcome,
                       infraSubclass=subclass)
        register.accept(record)
        records.append(record)
    return records, module.summarize(records, tasks)


def violations(summary, records):
    """What REQ-009 forbids in a summary: infra errors counted as a pass, a fail or zero."""
    found = []
    infra = sum(r["outcome"] == "infra-error" for r in records)
    passed = sum(r["outcome"] == "pass" for r in records)
    failed = sum(r["outcome"] == "fail" for r in records)
    if summary["counts"]["infra-error"] != infra:
        found.append("infra-not-counted-apart")
    if summary["agentDenominator"] != passed + failed or summary["passRate"] != [passed, passed + failed]:
        found.append("infra-in-agent-denominator")
    if summary["passRateBounds"] != [[passed, passed + failed + infra], [passed + infra, passed + failed + infra]]:
        found.append("bounds-hide-infra")
    if summary["infraRate"] != [infra, len(records)]:
        found.append("infra-rate")
    return found


TALLY = 'counts.update(t["outcome"] for t in records.values())'
WRONG_TALLIES = {  # the SPEC-049 T014 mistake and its relatives, as variants of the module's tally
    "as fail": 'counts.update("fail" if t["outcome"] == "infra-error" else t["outcome"] for t in records.values())',
    "as pass": 'counts.update("pass" if t["outcome"] == "infra-error" else t["outcome"] for t in records.values())',
    "as zero": 'counts.update(t["outcome"] for t in records.values() if t["outcome"] != "infra-error")',
}


def variant(replacement):
    """harness_trials with its tally line replaced."""
    source = Path(trials.__file__).read_text()
    assert source.count(TALLY) == 1
    name = trials.__name__ + "_variant"
    module = types.ModuleType(name)
    module.__file__, module.__package__ = trials.__file__, trials.__package__
    sys.modules[name] = module
    try:
        exec(compile(source.replace(TALLY, replacement), trials.__file__, "exec"), module.__dict__)
    finally:
        del sys.modules[name]
    return module


class InfraThresholdControlTests(unittest.TestCase):
    """SC-009 / procedure_009 (T015): under, at and over the OD-5 threshold."""

    def checked(self, *args, **kwargs):
        records, summary = build_job(*args, **kwargs)
        self.assertEqual(violations(summary, records), [])
        return records, summary

    def test_under_threshold(self):
        _, summary = self.checked({5: "runtime-crash"}, recovered=(2,))
        self.assertEqual(summary["counts"], {"pass": 10, "fail": 9, "infra-error": 1, "not-attempted": 0})
        self.assertEqual(summary["infraRate"], [1, 20])
        self.assertEqual(summary["passRate"], [10, 19])
        self.assertEqual(summary["passRateBounds"], [[10, 20], [11, 20]])
        self.assertEqual(summary["state"], "complete")

    def test_at_threshold(self):
        _, summary = self.checked({1: "setup", 6: "verifier-crash"})
        self.assertEqual(summary["infraRate"], [2, 20])  # exactly 10 %: not over
        self.assertEqual(summary["infraBySubclass"], {"setup": 1, "verifier-crash": 1})
        self.assertEqual(summary["state"], "complete")

    def test_over_threshold(self):
        _, summary = self.checked({1: "setup", 6: "provider", 11: "config-drift"})
        self.assertEqual(summary["infraRate"], [3, 20])
        self.assertEqual(summary["tasksLostAllTrials"], [])  # the threshold alone makes it invalid
        self.assertEqual(summary["state"], "invalid")
        self.assertEqual(summary["passRate"], [9, 17])  # trial 6 would have passed; it counts nowhere

    def test_task_losing_all_trials_at_threshold(self):
        # Ten tasks of two trials: task-0 loses both (2 of 20, exactly 10 %), so only the lost task decides.
        _, summary = self.checked({0: "provider", 1: "provider"}, sizes=(2,) * 10)
        self.assertEqual(summary["infraRate"], [2, 20])
        self.assertEqual(summary["tasksLostAllTrials"], ["task-0"])
        self.assertEqual(summary["state"], "invalid")

    def test_rerun_then_pass_counts_once(self):
        records, summary = self.checked({}, recovered=(0, 2, 4))
        self.assertEqual(summary["counts"]["pass"], 10)
        self.assertEqual(summary["counts"]["infra-error"], 0)
        self.assertEqual([len(r["attempts"]) for r in records[:5]], [2, 1, 2, 1, 2])

    def test_quota_stop_under_threshold(self):
        _, summary = self.checked({}, quota_stop_at=17)
        self.assertEqual(summary["counts"]["not-attempted"], 2)
        self.assertEqual(summary["infraBySubclass"], {"quota-stop": 1})
        self.assertEqual(summary["state"], "stopped")

    def test_threshold_divides_by_registered_trials(self):
        # 2 infra of 20 registered is 10 %; of the 18 attempted it would be over.
        _, summary = self.checked({1: "provider"}, quota_stop_at=17)
        self.assertEqual(summary["infraRate"], [2, 20])
        self.assertEqual(summary["counts"]["not-attempted"], 2)
        self.assertEqual(summary["state"], "stopped")

    def test_quota_stop_over_threshold(self):
        _, summary = self.checked({1: "provider", 6: "provider"}, quota_stop_at=17)
        self.assertEqual(summary["infraRate"], [3, 20])
        self.assertEqual(summary["state"], "invalid")

    def test_wrong_accounting_is_caught(self):
        """Negative control: summarize variants that count infra errors as a fail, a pass or zero."""
        for name, replacement in WRONG_TALLIES.items():
            with self.subTest(name):
                records, summary = build_job({1: "setup", 6: "provider", 11: "config-drift"},
                                             module=variant(replacement))
                self.assertIn("infra-not-counted-apart", violations(summary, records))
                self.assertNotEqual(summary["state"], "invalid")  # the invalid job would pass unseen


if __name__ == "__main__":
    unittest.main()
