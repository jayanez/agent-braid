# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-082 T014: trial records, the frozen infra classification rule, run ids and accounting.

Pure checks over records SPEC-084 produces (REQ-009 to REQ-011). The classification
rule is frozen text pinned by SHA-256 before any data; every trial record names it.
The run-id register issues each attempt a fresh run id, workspace id and nonce, and
accepts a result only from the trial and run it was issued to, so reuse is detected
by provenance, never by equal result bytes. ``summarize`` applies the REQ-009
accounting: the unit is the registered trial, infra errors leave the agent
denominator and bound the pass rate both ways, and OD-5 decides validity. Refusals are
``CorpusError`` with a reason code and JSON Pointer. Nothing here runs a trial or
grants anything (``executionAuthorization`` is false).
"""
from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from fractions import Fraction
from hashlib import sha256
import secrets

from .harness_task_corpus import CorpusError, _require, check_schema

TRIAL_SCHEMA = "harness-trial-record.schema.json"
MAX_ATTEMPTS = 3  # OD-5: the first attempt and at most two reruns
INFRA_THRESHOLD = Fraction(1, 10)  # OD-5: a job over 10 % infra-error trials is invalid
CONFIG_KEYS = ("modelId", "reasoningEffort", "hostVersion", "agentVersion", "cpus", "memoryMiB", "diskMiB",
               "timeoutSeconds", "networkPolicy", "imageDigest")

CLASSIFICATION_RULE = """\
braid-harness-infra-classification/v0.1 (SPEC-082 REQ-009, frozen before data)
An attempt's outcome is decided from its recorded observation by the first rule that applies:
1. The start state is not clean (workspace used before, host or session cache not empty), or setup did not
   complete: infra-error setup.
2. The observed configuration is missing, or any of modelId, reasoningEffort, hostVersion, agentVersion, cpus,
   memoryMiB, diskMiB, timeoutSeconds, networkPolicy or imageDigest differs from the request: infra-error
   config-drift.
3. The provider reported a usage limit or quota stop: infra-error quota-stop.
4. The provider reported any other error that ended the attempt: infra-error provider.
5. The host or agent runtime crashed for a reason other than the agent's own actions: infra-error runtime-crash.
6. The elapsed time exceeds the requested timeout: fail.
7. The verifier crashed or produced no verdict: infra-error verifier-crash.
8. Otherwise the verifier's verdict: pass or fail.
A trial has at most three attempts. Its outcome is that of its first attempt that is not an infra error; it is
infra-error, with the last attempt's subclass, only when every attempt is. A trial without attempts is
not-attempted.
"""
CLASSIFICATION_RULE_SHA256 = sha256(CLASSIFICATION_RULE.encode("utf-8")).hexdigest()
PINNED_RULE_SHA256 = "0cd4c6f2dc8fe097a61303875b0a7c3dcb6bf37cef84f87c0afd41d5d635bc75"  # the rule text above; changing it means a new rule version


@dataclass(frozen=True)
class Observation:
    """What an attempt's logs recorded; the input of the frozen rule."""

    start_clean: bool
    setup_completed: bool
    observed: Mapping | None
    quota_stop: bool = False
    provider_error: bool = False
    runtime_crash: bool = False
    elapsed_seconds: float | None = None
    verdict: str | None = None  # "pass", "fail", or None when the verifier crashed


def classify(requested: Mapping, observation: Observation) -> tuple[str, str]:
    """(outcome, infraSubclass) under the frozen rule; subclass is not-applicable unless infra-error."""
    if not (observation.start_clean and observation.setup_completed):
        return "infra-error", "setup"
    if observation.observed is None or drifted(requested, observation.observed):
        return "infra-error", "config-drift"
    if observation.quota_stop:
        return "infra-error", "quota-stop"
    if observation.provider_error:
        return "infra-error", "provider"
    if observation.runtime_crash:
        return "infra-error", "runtime-crash"
    if observation.elapsed_seconds is not None and observation.elapsed_seconds > requested["timeoutSeconds"]:
        return "fail", "not-applicable"
    if observation.verdict not in ("pass", "fail"):
        return "infra-error", "verifier-crash"
    return observation.verdict, "not-applicable"


def drifted(requested: Mapping, observed: Mapping) -> bool:
    return any(observed.get(key) != requested.get(key) for key in CONFIG_KEYS)


def trial_outcome(attempts: list[Mapping]) -> tuple[str, str]:
    """REQ-009 accounting of one trial from its attempts."""
    for attempt in attempts:
        if attempt["outcome"] != "infra-error":
            return attempt["outcome"], "not-applicable"
    if not attempts:
        return "not-attempted", "not-applicable"
    return "infra-error", attempts[-1]["infraSubclass"]


def validate_trial(record: Mapping, pinned: str = PINNED_RULE_SHA256) -> None:
    """Refuse a trial record that breaks the schema, the frozen rule or the accounting."""
    check_schema(record, TRIAL_SCHEMA)
    _require(record["classificationRuleSha256"] == pinned, "rule-not-frozen", "/classificationRuleSha256")
    attempts = record["attempts"]
    run_ids = []
    for index, attempt in enumerate(attempts):
        pointer = f"/attempts/{index}"
        _require(attempt["attempt"] == index + 1, "attempt-order", pointer + "/attempt")
        _require(index == len(attempts) - 1 or attempt["outcome"] == "infra-error", "attempt-after-outcome",
                 pointer)
        _require(attempt["runId"] not in run_ids, "run-id-reused", pointer + "/runId")
        run_ids.append(attempt["runId"])
        if attempt["outcome"] in ("pass", "fail"):
            _require(not drifted(record["requested"], attempt["observed"]), "drift-scored", pointer + "/outcome")
        if attempt["outcome"] == "pass":
            _require(attempt["elapsedSeconds"] <= record["requested"]["timeoutSeconds"], "overtime-pass",
                     pointer + "/outcome")
    _require((record["outcome"], record["infraSubclass"]) == trial_outcome(attempts), "outcome-mismatch",
             "/outcome")


# --- run-id register (REQ-011) -----------------------------------------------------------


@dataclass
class RunRegister:
    """Issues fresh run ids, workspace ids and nonces, and accepts each result once.

    ``nonce`` is the source of nonces (32 lowercase hex characters); tests inject one.
    """

    nonce: Callable[[], str] = field(default=lambda: secrets.token_hex(16))
    issued: dict[str, tuple[str, str, str]] = field(default_factory=dict)  # runId -> (trialId, workspaceId, nonce)
    accepted: set[str] = field(default_factory=set)

    def start(self, trial_id: str) -> tuple[str, str, str]:
        """(runId, workspaceId, nonce) for a new attempt of ``trial_id``."""
        number = len(self.issued) + 1
        run_id, workspace_id, nonce = f"run-{number:06d}", f"ws-{number:06d}", self.nonce()
        self.issued[run_id] = (trial_id, workspace_id, nonce)
        return run_id, workspace_id, nonce

    def accept(self, record: Mapping) -> None:
        """Accept a trial's attempts once, each only with the ids and nonce issued to that trial."""
        staged = []
        for index, attempt in enumerate(record["attempts"]):
            pointer = f"/attempts/{index}"
            run_id = attempt["runId"]
            _require(run_id in self.issued, "run-id-not-issued", pointer + "/runId")
            _require(run_id not in self.accepted and run_id not in staged, "run-id-reused", pointer + "/runId")
            trial_id, workspace_id, nonce = self.issued[run_id]
            _require(trial_id == record["trialId"], "nonce-foreign", pointer + "/nonce")
            _require(attempt["nonce"] == nonce, "nonce-mismatch", pointer + "/nonce")
            _require(attempt["workspaceId"] == workspace_id, "workspace-mismatch", pointer + "/workspaceId")
            staged.append(run_id)
        self.accepted.update(staged)


# --- job accounting (REQ-009, OD-5) ------------------------------------------------------


def summarize(trials: Iterable[Mapping], tasks: Mapping[str, Iterable[str]]) -> dict:
    """Summary of one job: counts, the agent denominator, two-sided bounds and the job state.

    ``tasks`` maps each task reference (a task id or a private commitment) to the ids of
    its registered trials; every registered trial must have exactly one record.
    """
    records = {}
    for index, trial in enumerate(trials):
        _require(trial["trialId"] not in records, "duplicate-trial", f"/{index}/trialId")
        records[trial["trialId"]] = trial
    registered = [t for ids in tasks.values() for t in ids]
    _require(len(registered) == len(set(registered)) and set(registered) == set(records), "registration-mismatch")
    counts = {k: 0 for k in ("pass", "fail", "infra-error", "not-attempted")}
    subclasses: dict[str, int] = {}
    for trial in records.values():
        counts[trial["outcome"]] += 1
        if trial["outcome"] == "infra-error":
            subclasses[trial["infraSubclass"]] = subclasses.get(trial["infraSubclass"], 0) + 1
    total, infra = len(registered), counts["infra-error"]
    passed, failed = counts["pass"], counts["fail"]
    lost = sorted(ref for ref, ids in tasks.items()
                  if ids and all(records[t]["outcome"] == "infra-error" for t in ids))
    if total and (Fraction(infra, total) > INFRA_THRESHOLD or lost):
        state = "invalid"
    elif counts["not-attempted"] or subclasses.get("quota-stop"):
        state = "stopped"
    else:
        state = "complete"
    scored = passed + failed
    return {
        "registered": total, "counts": counts, "infraBySubclass": dict(sorted(subclasses.items())),
        "infraRate": [infra, total], "tasksLostAllTrials": lost,
        "agentDenominator": scored,
        "passRate": [passed, scored],
        # Infra-error trials counted as all failing, then as all passing.
        "passRateBounds": [[passed, scored + infra], [passed + infra, scored + infra]],
        "state": state, "executionAuthorization": False,
    }
