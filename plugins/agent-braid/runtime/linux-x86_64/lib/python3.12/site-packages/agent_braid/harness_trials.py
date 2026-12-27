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

from collections import Counter
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from fractions import Fraction
from hashlib import sha256
import secrets

from .harness_task_corpus import CorpusError, _require, check_schema

PRE_TIMEOUT_SUBCLASSES = ("setup", "config-drift", "quota-stop", "provider", "runtime-crash")  # rules 1 to 5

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
# The rule text above, pinned: changing it means a new rule version and a new hash.
PINNED_RULE_SHA256 = "0cd4c6f2dc8fe097a61303875b0a7c3dcb6bf37cef84f87c0afd41d5d635bc75"


@dataclass(frozen=True)
class Observation:
    """What an attempt's logs recorded; the input of the frozen rule."""

    start_clean: bool
    setup_completed: bool
    observed: Mapping | None
    elapsed_seconds: float
    quota_stop: bool = False
    provider_error: bool = False
    runtime_crash: bool = False
    verdict: str | None = None  # "pass", "fail", or None when the verifier crashed


def classify(requested: Mapping, observation: Observation) -> tuple[str, str]:
    """(outcome, infraSubclass) under the frozen rule; subclass is not-applicable unless infra-error."""
    elapsed = observation.elapsed_seconds
    _require(type(elapsed) in (int, float) and elapsed >= 0, "invalid-observation")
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
    if elapsed > requested["timeoutSeconds"]:
        return "fail", "not-applicable"
    if observation.verdict not in ("pass", "fail"):
        return "infra-error", "verifier-crash"
    return observation.verdict, "not-applicable"


def drifted(requested: Mapping, observed: Mapping) -> bool:
    return any(observed.get(key) != requested.get(key) for key in CONFIG_KEYS)


def trial_outcome(attempts: list[Mapping]) -> tuple[str, str]:
    """REQ-009 accounting of one trial from its attempts."""
    if not attempts:
        return "not-attempted", "not-applicable"
    for attempt in attempts:
        if attempt["outcome"] != "infra-error":
            return attempt["outcome"], "not-applicable"
    return "infra-error", attempts[-1]["infraSubclass"]


def _check_infra_attempt(requested: Mapping, attempt: Mapping, pointer: str) -> None:
    """An infra-error subclass agrees with what the record shows, under the frozen rule.

    Setup completion is not recorded, so ``setup`` cannot be refuted on a clean start.
    """
    subclass, pointer = attempt["infraSubclass"], pointer + "/infraSubclass"
    if not all(attempt["startState"].values()):
        _require(subclass == "setup", "subclass-contradicts-rule", pointer)  # rule 1
        return
    if subclass == "setup":
        return
    observed = attempt["observed"]
    _require((subclass == "config-drift") == (observed is None or drifted(requested, observed)),
             "subclass-contradicts-rule", pointer)  # rule 2
    elapsed = attempt["elapsedSeconds"]
    if elapsed is not None and elapsed > requested["timeoutSeconds"]:
        _require(subclass in PRE_TIMEOUT_SUBCLASSES, "subclass-contradicts-rule", pointer)  # rule 6 before 7


def validate_trial(record: Mapping, pinned: str = PINNED_RULE_SHA256) -> None:
    """Refuse a trial record that breaks the schema, the frozen rule or the accounting."""
    check_schema(record, TRIAL_SCHEMA)
    _require(record["classificationRuleSha256"] == pinned, "rule-not-frozen", "/classificationRuleSha256")
    requested, attempts = record["requested"], record["attempts"]
    run_ids = set()
    for index, attempt in enumerate(attempts):
        pointer = f"/attempts/{index}"
        _require(attempt["attempt"] == index + 1, "attempt-order", f"{pointer}/attempt")
        _require(index == len(attempts) - 1 or attempt["outcome"] == "infra-error", "attempt-after-outcome",
                 pointer)
        _require(attempt["runId"] not in run_ids, "run-id-reused", f"{pointer}/runId")
        run_ids.add(attempt["runId"])
        if attempt["outcome"] == "infra-error":
            _check_infra_attempt(requested, attempt, pointer)
        else:
            _require(not drifted(requested, attempt["observed"]), "drift-scored", f"{pointer}/outcome")
        if attempt["outcome"] == "pass":
            _require(attempt["elapsedSeconds"] <= requested["timeoutSeconds"], "overtime-pass",
                     f"{pointer}/outcome")
    _require((record["outcome"], record["infraSubclass"]) == trial_outcome(attempts), "outcome-mismatch",
             "/outcome")


# --- run-id register (REQ-011) -----------------------------------------------------------


@dataclass
class RunRegister:
    """Issues fresh run ids, workspace ids and nonces, and accepts each trial's results once.

    ``nonce`` is the source of nonces (32 lowercase hex characters); tests inject one.
    A trial gets at most three runs (OD-5), and its record must carry every run issued
    to it, in issue order, so no failed attempt can be dropped.
    """

    nonce: Callable[[], str] = field(default=lambda: secrets.token_hex(16))
    issued: dict[str, tuple[str, str, str]] = field(default_factory=dict)  # runId -> (trialId, workspaceId, nonce)
    runs: dict[str, list[str]] = field(default_factory=dict)  # trialId -> runIds in issue order
    accepted: set[str] = field(default_factory=set)

    def start(self, trial_id: str) -> tuple[str, str, str]:
        """(runId, workspaceId, nonce) for a new attempt of ``trial_id``."""
        runs = self.runs.setdefault(trial_id, [])
        _require(len(runs) < MAX_ATTEMPTS, "too-many-attempts")
        number = len(self.issued) + 1
        run_id, workspace_id, nonce = f"run-{number:06d}", f"ws-{number:06d}", self.nonce()
        self.issued[run_id] = (trial_id, workspace_id, nonce)
        runs.append(run_id)
        return run_id, workspace_id, nonce

    def accept(self, record: Mapping) -> None:
        """Accept a trial's attempts once, each only with the ids and nonce issued to that trial."""
        staged = []
        for index, attempt in enumerate(record["attempts"]):
            pointer = f"/attempts/{index}"
            run_id = attempt["runId"]
            _require(run_id in self.issued, "run-id-not-issued", f"{pointer}/runId")
            _require(run_id not in self.accepted and run_id not in staged, "run-id-reused", f"{pointer}/runId")
            trial_id, workspace_id, nonce = self.issued[run_id]
            _require(trial_id == record["trialId"], "nonce-foreign", f"{pointer}/nonce")
            _require(attempt["nonce"] == nonce, "nonce-mismatch", f"{pointer}/nonce")
            _require(attempt["workspaceId"] == workspace_id, "workspace-mismatch", f"{pointer}/workspaceId")
            staged.append(run_id)
        _require(staged == self.runs.get(record["trialId"], []), "attempts-incomplete", "/attempts")
        self.accepted.update(staged)


# --- job accounting (REQ-009, OD-5) ------------------------------------------------------


def _task_key(record: Mapping) -> str:
    ref = record["taskRef"]
    return ref["taskId"] if "taskId" in ref else ref["privateCommitment"]


def summarize(trials: Iterable[Mapping], tasks: Mapping[str, Iterable[str]],
              pinned: str = PINNED_RULE_SHA256) -> dict:
    """Summary of one job: counts, the agent denominator, two-sided bounds and the job state.

    ``tasks`` maps each task reference (a task id or a private commitment) to the ids of
    its registered trials; every registered trial must have exactly one valid record of
    this job naming that task.
    """
    tasks = {ref: tuple(ids) for ref, ids in tasks.items()}
    _require(bool(tasks) and all(tasks.values()), "registration-mismatch")
    owner = {t: ref for ref, ids in tasks.items() for t in ids}
    registered = [t for ids in tasks.values() for t in ids]
    _require(len(owner) == len(registered), "registration-mismatch")
    records: dict[str, Mapping] = {}
    for index, trial in enumerate(trials):
        try:
            validate_trial(trial, pinned)
        except CorpusError as error:
            raise CorpusError(error.code, f"/{index}{error.pointer}") from None
        _require(trial["trialId"] not in records, "duplicate-trial", f"/{index}/trialId")
        _require(trial["jobId"] == next(iter(records.values()), trial)["jobId"], "mixed-jobs", f"/{index}/jobId")
        _require(owner.get(trial["trialId"], _task_key(trial)) == _task_key(trial), "task-ref-mismatch",
                 f"/{index}/taskRef")
        records[trial["trialId"]] = trial
    _require(set(records) == set(owner), "registration-mismatch")

    counts = Counter({k: 0 for k in ("pass", "fail", "infra-error", "not-attempted")})
    counts.update(t["outcome"] for t in records.values())
    subclasses = Counter(t["infraSubclass"] for t in records.values() if t["outcome"] == "infra-error")
    total, infra, passed, failed = len(registered), counts["infra-error"], counts["pass"], counts["fail"]
    scored = passed + failed
    lost = sorted(ref for ref, ids in tasks.items() if all(records[t]["outcome"] == "infra-error" for t in ids))
    if Fraction(infra, total) > INFRA_THRESHOLD or lost:
        state = "invalid"
    elif counts["not-attempted"] or subclasses["quota-stop"]:
        state = "stopped"
    else:
        state = "complete"
    return {
        "registered": total,
        "counts": dict(counts),
        "infraBySubclass": dict(sorted(subclasses.items())),
        "infraRate": [infra, total],
        "tasksLostAllTrials": lost,
        "agentDenominator": scored,
        "passRate": [passed, scored],
        # Infra-error trials counted as all failing, then as all passing.
        "passRateBounds": [[passed, scored + infra], [passed + infra, scored + infra]],
        "state": state,
        "executionAuthorization": False,
    }
