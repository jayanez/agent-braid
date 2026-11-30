# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-082 T014 (REQ-009 / SC-009, REQ-010 / SC-010, REQ-011 / SC-011): trial records and accounting.

Synthetic trial records only. Each case states the expected outcome or refusal code.
The mutation control rewrites the module once per guard (each ``_require`` condition
forced true, each ``if`` condition negated) and requires some case to notice.
"""
from __future__ import annotations

import ast
from pathlib import Path
import sys
import types
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_harness_task_schemas as S  # noqa: E402  (fixtures only)

from agent_braid import harness_trials as trials  # noqa: E402

NA = "not-applicable"
RULE = trials.PINNED_RULE_SHA256


def trial(**overrides):
    return S.trial(**{"classificationRuleSha256": RULE, **overrides})


def observation(**overrides):
    base = dict(start_clean=True, setup_completed=True, observed=S.config(), elapsed_seconds=10.0, verdict="pass")
    return trials.Observation(**{**base, **overrides})


def scored(outcome="pass", number=1, run="run-000001", **extra):
    return S.attempt(attempt=number, runId=run, outcome=outcome, **extra)


def infra(number, subclass="provider", run=None):
    return S.infra_attempt(number, subclass) | ({"runId": run} if run else {})


def outcome_of(trial_id, outcome, subclass=NA):
    attempts = {"pass": [scored()], "fail": [scored("fail")], "not-attempted": [],
                "infra-error": [infra(1, subclass)]}[outcome]
    return trial(trialId=trial_id, attempts=attempts, outcome=outcome, infraSubclass=subclass)


def job(*outcomes):
    """A job whose task i holds trials 2i and 2i+1; outcomes are (outcome, subclass) or outcome."""
    records, tasks = [], {}
    for index, item in enumerate(outcomes):
        outcome, subclass = item if isinstance(item, tuple) else (item, NA)
        records.append(outcome_of(f"t{index}", outcome, subclass))
        tasks.setdefault(f"task-{index // 2}", []).append(f"t{index}")
    return records, tasks


def cases():
    """(label, expected, call(module)); expected is a value, or ("refuse", code, pointer)."""
    out = []

    def add(label, expected, call):
        out.append((label, expected, call))

    req = S.config()
    # Frozen classification rule, in precedence order.
    add("clean pass", ("pass", NA), lambda m: m.classify(req, observation()))
    add("clean fail", ("fail", NA), lambda m: m.classify(req, observation(verdict="fail")))
    add("dirty start", ("infra-error", "setup"), lambda m: m.classify(req, observation(start_clean=False)))
    add("setup failed", ("infra-error", "setup"), lambda m: m.classify(req, observation(setup_completed=False)))
    add("setup before drift", ("infra-error", "setup"),
        lambda m: m.classify(req, observation(setup_completed=False, observed=None)))
    add("nothing observed", ("infra-error", "config-drift"), lambda m: m.classify(req, observation(observed=None)))
    for key, value in (("modelId", "other"), ("reasoningEffort", "low"), ("imageDigest", NA), ("cpus", 4)):
        add(f"drift {key}", ("infra-error", "config-drift"),
            lambda m, k=key, v=value: m.classify(req, observation(observed=S.config(**{k: v}))))
    add("drift before quota", ("infra-error", "config-drift"),
        lambda m: m.classify(req, observation(observed=None, quota_stop=True)))
    add("quota stop", ("infra-error", "quota-stop"), lambda m: m.classify(req, observation(quota_stop=True)))
    add("quota before provider", ("infra-error", "quota-stop"),
        lambda m: m.classify(req, observation(quota_stop=True, provider_error=True)))
    add("provider", ("infra-error", "provider"), lambda m: m.classify(req, observation(provider_error=True)))
    add("provider before crash", ("infra-error", "provider"),
        lambda m: m.classify(req, observation(provider_error=True, runtime_crash=True)))
    add("runtime crash", ("infra-error", "runtime-crash"), lambda m: m.classify(req, observation(runtime_crash=True)))
    add("crash before overtime", ("infra-error", "runtime-crash"),
        lambda m: m.classify(req, observation(runtime_crash=True, elapsed_seconds=901.0)))
    add("overtime is a fail", ("fail", NA), lambda m: m.classify(req, observation(elapsed_seconds=900.5)))
    add("at the timeout is scored", ("pass", NA), lambda m: m.classify(req, observation(elapsed_seconds=900.0)))
    add("overtime before verifier crash", ("fail", NA),
        lambda m: m.classify(req, observation(elapsed_seconds=901.0, verdict=None)))
    add("verifier crash", ("infra-error", "verifier-crash"), lambda m: m.classify(req, observation(verdict=None)))
    add("unknown verdict", ("infra-error", "verifier-crash"), lambda m: m.classify(req, observation(verdict="ok")))

    # Trial accounting and validation.
    add("trial outcome: none", ("not-attempted", NA), lambda m: m.trial_outcome([]))
    add("trial outcome: rerun passes", ("pass", NA), lambda m: m.trial_outcome([infra(1), scored(number=2)]))
    add("trial outcome: all infra", ("infra-error", "setup"),
        lambda m: m.trial_outcome([infra(1), infra(2), infra(3, "setup")]))
    for index, record in enumerate(S.POSITIVES[S.TRIAL]()):
        record = {**record, "classificationRuleSha256": RULE}
        add(f"valid trial {index}", None, lambda m, r=record: m.validate_trial(r))
    add("schema refusal", ("refuse", "schema-unknown-key", "/score"), lambda m: m.validate_trial(trial(score=1)))
    add("rule not frozen", ("refuse", "rule-not-frozen", "/classificationRuleSha256"),
        lambda m: m.validate_trial(trial(classificationRuleSha256=S.HEX)))
    add("attempt order", ("refuse", "attempt-order", "/attempts/0/attempt"),
        lambda m: m.validate_trial(trial(attempts=[scored(number=2)])))
    add("attempt after a scored one", ("refuse", "attempt-after-outcome", "/attempts/0"),
        lambda m: m.validate_trial(trial(attempts=[scored(), infra(2)], outcome="pass")))
    add("run id reused in a trial", ("refuse", "run-id-reused", "/attempts/1/runId"),
        lambda m: m.validate_trial(trial(attempts=[infra(1, run="run-x"), scored(number=2, run="run-x")])))
    add("drift scored (SC-010)", ("refuse", "drift-scored", "/attempts/0/outcome"),
        lambda m: m.validate_trial(trial(attempts=[scored(observed=S.config(modelId="other"))])))
    add("drift scored as fail", ("refuse", "drift-scored", "/attempts/0/outcome"),
        lambda m: m.validate_trial(trial(attempts=[scored("fail", observed=S.config(reasoningEffort="low"))],
                                         outcome="fail")))
    add("drift recorded as infra", None,
        lambda m: m.validate_trial(trial(attempts=[S.attempt(observed=S.config(modelId="other"), outcome="infra-error",
                                                             infraSubclass="config-drift")],
                                         outcome="infra-error", infraSubclass="config-drift")))
    add("overtime pass", ("refuse", "overtime-pass", "/attempts/0/outcome"),
        lambda m: m.validate_trial(trial(attempts=[scored(elapsedSeconds=900.5)])))
    add("overtime fail", None, lambda m: m.validate_trial(trial(attempts=[scored("fail", elapsedSeconds=900.5)],
                                                                outcome="fail")))
    add("outcome mismatch", ("refuse", "outcome-mismatch", "/outcome"),
        lambda m: m.validate_trial(trial(outcome="fail")))
    add("subclass mismatch", ("refuse", "outcome-mismatch", "/outcome"),
        lambda m: m.validate_trial(trial(attempts=[infra(1), infra(2, "setup")], outcome="infra-error",
                                         infraSubclass="provider")))

    # Run-id register (SC-011).
    def register_flow(m, mutate=None, second=None):
        register = m.RunRegister(nonce=iter(f"{i:032x}" for i in range(1, 100)).__next__)
        records = []
        for trial_id in ("trial-1", "trial-2"):
            run_id, workspace_id, nonce = register.start(trial_id)
            records.append(trial(trialId=trial_id, attempts=[scored(run=run_id, workspaceId=workspace_id,
                                                                    nonce=nonce)]))
        if mutate:
            mutate(records)
        for record in records:
            register.accept(record)
        if second:
            register.accept(second(records))
        return [a["resultSha256"] for r in records for a in r["attempts"]]

    add("two trials, identical result bytes", [S.HEX, S.HEX], lambda m: register_flow(m))
    add("fresh ids", 3, lambda m: (lambda r: len({r.start("a")[1], r.start("a")[1], r.start("b")[1]}))(
        m.RunRegister()))

    def swap(records):
        records[1]["attempts"][0]["nonce"] = records[0]["attempts"][0]["nonce"]
    add("nonce of another run", ("refuse", "nonce-mismatch", "/attempts/0/nonce"),
        lambda m: register_flow(m, swap))

    def foreign(records):
        records[1]["attempts"][0].update({k: records[0]["attempts"][0][k] for k in ("runId", "nonce", "workspaceId")})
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
        lambda m: register_flow(m, second=lambda records: records[0]))

    def twice_in_one(records):
        records[0]["attempts"] = [infra(1) | {k: records[0]["attempts"][0][k] for k in ("runId", "nonce", "workspaceId")},
                                  {**records[0]["attempts"][0], "attempt": 2}]
    add("run id twice in one record", ("refuse", "run-id-reused", "/attempts/1/runId"),
        lambda m: register_flow(m, twice_in_one))

    # Job accounting (REQ-009, OD-5).
    add("registration: missing record", ("refuse", "registration-mismatch", ""),
        lambda m: m.summarize(job("pass")[0], {"task-0": ["t0", "t1"]}))
    add("registration: unregistered record", ("refuse", "registration-mismatch", ""),
        lambda m: m.summarize(job("pass", "pass")[0], {"task-0": ["t0"]}))
    add("registration: trial in two tasks", ("refuse", "registration-mismatch", ""),
        lambda m: m.summarize(job("pass")[0], {"task-0": ["t0"], "task-1": ["t0"]}))
    add("duplicate trial", ("refuse", "duplicate-trial", "/1/trialId"),
        lambda m: m.summarize(job("pass")[0] * 2, {"task-0": ["t0"]}))
    rerun = [trial(trialId="t0", attempts=[infra(1), scored(number=2, run="run-0002")])]
    add("rerun counts once, as a pass", ({"pass": 1, "fail": 0, "infra-error": 0, "not-attempted": 0}, [1, 1]),
        lambda m: (lambda s: (s["counts"], s["passRate"]))(m.summarize(rerun, {"task-0": ["t0"]})))
    mixed = job(*["pass"] * 6, *["fail"] * 3, ("infra-error", "provider"))
    add("bounds and denominator", (9, [6, 9], [[6, 10], [7, 10]], {"provider": 1}, [1, 10]),
        lambda m: (lambda s: (s["agentDenominator"], s["passRate"], s["passRateBounds"], s["infraBySubclass"],
                              s["infraRate"]))(m.summarize(*mixed)))
    add("complete", "complete", lambda m: m.summarize(*job("pass", "fail"))["state"])
    setup = ("infra-error", "setup")
    add("over threshold is invalid", ("invalid", []),
        lambda m: (lambda s: (s["state"], s["tasksLostAllTrials"]))(
            m.summarize(*job(*["pass"] * 7, setup, "pass", setup))))
    add("at threshold is valid", "complete", lambda m: m.summarize(*mixed)["state"])
    lost = job(*["pass"] * 18, ("infra-error", "provider"), ("infra-error", "provider"))
    add("task lost all trials", ("invalid", ["task-9"]),
        lambda m: (lambda s: (s["state"], s["tasksLostAllTrials"]))(m.summarize(*lost)))
    two_trials = ([outcome_of("a", "pass"), outcome_of("b", "infra-error", "provider")] +
                  [outcome_of(f"c{i}", "pass") for i in range(18)])
    add("task keeps a trial", ("complete", []),
        lambda m: (lambda s: (s["state"], s["tasksLostAllTrials"]))(m.summarize(
            two_trials, {"task-0": ["a", "b"], **{f"task-{i + 1}": [f"c{i}"] for i in range(18)}})))
    quota = ("infra-error", "quota-stop")
    add("quota stop under threshold", "stopped",
        lambda m: m.summarize(*job(*["pass"] * 18, quota, "not-attempted"))["state"])
    add("quota stop over threshold", "invalid",
        lambda m: m.summarize(*job(*["pass"] * 15, ("infra-error", "provider"), "pass", ("infra-error", "provider"),
                                   quota, "not-attempted"))["state"])
    add("not attempted only", "stopped", lambda m: m.summarize(*job("pass", "not-attempted"))["state"])
    add("empty job", "complete", lambda m: m.summarize([], {})["state"])
    add("summary authorizes nothing", False, lambda m: m.summarize(*job("pass"))["executionAuthorization"])
    return out


def run_case(module, expected, call):
    try:
        got = call(module)
    except module.CorpusError as error:
        got = ("refuse", error.code, error.pointer)
    except Exception as error:  # a guard that stops a crash counts as noticed
        return f"crashed with {type(error).__name__}"
    return None if got == expected else f"got {got!r}"


class TrialTests(unittest.TestCase):
    def test_rule_is_frozen(self):
        self.assertEqual(trials.CLASSIFICATION_RULE_SHA256, trials.PINNED_RULE_SHA256)
        self.assertIn("braid-harness-infra-classification/v0.1", trials.CLASSIFICATION_RULE)
        self.assertEqual(trials.MAX_ATTEMPTS, 3)

    def test_cases(self):
        for label, expected, call in cases():
            with self.subTest(label):
                self.assertIsNone(run_case(trials, expected, call))


def mutants(original):
    """(label, module) per guard: each ``_require`` condition forced true, each ``if`` test and
    comprehension filter negated."""
    source = Path(original.__file__).read_text()
    tree = ast.parse(source)
    sites = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "_require":
            sites.append(("require", node.lineno, node.col_offset))
        elif isinstance(node, (ast.If, ast.IfExp)):
            sites.append(("if", node.lineno, node.col_offset))
        elif isinstance(node, ast.comprehension):
            sites.extend(("filter", f.lineno, f.col_offset) for f in node.ifs)
    for kind, line, column in sites:
        mutant_tree = ast.parse(source)
        for node in ast.walk(mutant_tree):
            if kind == "filter" and isinstance(node, ast.comprehension):
                hits = [i for i, f in enumerate(node.ifs) if (f.lineno, f.col_offset) == (line, column)]
                if hits:
                    node.ifs[hits[0]] = ast.copy_location(ast.UnaryOp(ast.Not(), node.ifs[hits[0]]), node.ifs[hits[0]])
                    break
            if getattr(node, "lineno", None) == line and getattr(node, "col_offset", None) == column:
                if kind == "require" and isinstance(node, ast.Call):
                    node.args[0] = ast.copy_location(ast.Constant(True), node.args[0])
                    break
                if kind == "if" and isinstance(node, (ast.If, ast.IfExp)):
                    node.test = ast.copy_location(ast.UnaryOp(ast.Not(), node.test), node.test)
                    break
        ast.fix_missing_locations(mutant_tree)
        name = original.__name__ + "_mutant"
        module = types.ModuleType(name)
        module.__file__ = original.__file__
        module.__package__ = original.__package__
        sys.modules[name] = module  # dataclasses look their module up by name
        try:
            exec(compile(mutant_tree, original.__file__, "exec"), module.__dict__)
        finally:
            del sys.modules[name]
        yield f"{kind} at line {line}", module


GUARD_SITES = 29  # pinned: a new or removed guard must change this on purpose


class MutationControlTests(unittest.TestCase):
    def test_every_guard_is_needed(self):
        """procedure_009/010/011 negative control: disabling any guard makes some case fail."""
        all_cases = cases()
        labels, survivors = [], []
        for label, module in mutants(trials):
            labels.append(label)
            if all(run_case(module, expected, call) is None for _, expected, call in all_cases):
                survivors.append(label)
        self.assertEqual(survivors, [])
        self.assertEqual(len(labels), GUARD_SITES)


if __name__ == "__main__":
    unittest.main()
