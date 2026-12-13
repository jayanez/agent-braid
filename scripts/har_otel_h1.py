#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-086 T012 (REQ-003 / SC-004, REQ-004 / SC-005, REQ-011 / SC-012): H1 fixture check.

Read-only and offline. Three labelled blocks, never merged:

* ``committedSpec048And049``: what the committed (``git ls-tree HEAD``) SPEC-048 and SPEC-049
  evidence directories hold, how many records are converter inputs, and the report-row
  outcome classes of the committed SPEC-049 cohort report. This is the headline block.
* ``supplementarySpec080AndSpec072``: committed records in converter formats outside SPEC-048/049.
* ``syntheticTestFixtures``: synthetic records run through ``harness_otel.convert``. They are
  not committed SPEC-048/049 records.

The four rates follow procedure_004 and procedure_005 of the validation plan: identity retention
over bound attempts (unbound count beside it), outcome-class retention, redaction (seeded
canaries found in the output bytes) and the conformance-gap rate. A miss is reported, never
adjusted. Every result keeps ``executionAuthorization: false``.

    python3 scripts/har_otel_h1.py [--root DIR]
"""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from typing import Any, Mapping, Sequence

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from agent_braid import harness_otel as otel  # noqa: E402

CONVERTER_FORMATS = {
    "braid-harness-journal/v0.1": "journal record",
    "braid-harness-observation/v0.1": "observation record",
    "braid-harness-evaluation-registration/v0.1": "evaluation registration",
    "braid-harness-evaluation-report/v0.1": "evaluation report",
}
SCOPES = ("specs/048-harness-variant-laboratory", "specs/049-harness-evaluation-learning")
COHORT_REPORT = ("specs/049-harness-evaluation-learning/evidence/evaluation/"
                 "deterministic-cohort-20261112.json")
SERVICE_VERSION = "0.1.0a10"


def _git(root: Path, *args: str) -> bytes:
    return subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True).stdout


def committed_files(root: Path, prefixes: Sequence[str]) -> list[str]:
    names = _git(root, "ls-tree", "-r", "--name-only", "HEAD", "--", *prefixes).decode().splitlines()
    return sorted(names)


def committed_json(root: Path, name: str) -> tuple[Any, bytes] | None:
    raw = _git(root, "show", f"HEAD:{name}")
    try:
        return json.loads(raw), raw
    except ValueError:
        return None


def _rate(numerator: int, denominator: int) -> dict:
    return {"numerator": numerator, "denominator": denominator,
            "rate": (numerator / denominator) if denominator else None}


def survey(root: Path, prefixes: Sequence[str] = SCOPES) -> dict:
    """Count committed JSON records by converter-input format."""
    names = committed_files(root, prefixes)
    jsons = [n for n in names if n.endswith((".json", ".jsonl"))]
    by_format: dict[str, int] = {}
    inputs = 0
    unparsed = 0
    for name in jsons:
        found = committed_json(root, name)
        if found is None:
            unparsed += 1
            continue
        value = found[0]
        form = value.get("format") if isinstance(value, dict) else None
        key = form if form in CONVERTER_FORMATS else "other-or-no-format"
        by_format[key] = by_format.get(key, 0) + 1
        inputs += form in CONVERTER_FORMATS
    return {"committedFiles": len(names), "jsonFiles": len(jsons), "unparsedJsonlOrJson": unparsed,
            "converterInputRecords": inputs, "byFormat": dict(sorted(by_format.items()))}


def cohort_rows(root: Path) -> dict:
    """Report-row outcome classes of the committed SPEC-049 cohort summary (no conversion)."""
    found = committed_json(root, COHORT_REPORT)
    if found is None:
        return {"present": False}
    value, raw = found
    rows = value["results"]["rows"]
    counts: dict[str, int] = {}
    for row in rows:
        counts[row["outcome"]] = counts.get(row["outcome"], 0) + 1
    mapped = sum(1 for row in rows if row["outcome"] in otel.EVALUATION_OUTCOMES)
    keys = sorted({k for row in rows for k in row})
    return {"present": True, "path": COHORT_REPORT, "sha256": sha256(raw).hexdigest(),
            "rows": len(rows), "rowKeys": keys, "outcomeCounts": dict(sorted(counts.items())),
            "attemptIdOnRows": "attemptId" in keys,
            "rowOutcomeClassRetention": _rate(mapped, len(rows)),
            "basis": "table lookup of each row outcome against the closed class list of the "
                     "mapping contract (section 5); no span is produced because rows carry no "
                     "attemptId, no journal record exists to bind and the registration with "
                     "candidate hashes is not committed"}


def committed_a(root: Path) -> dict:
    scan = survey(root)
    rows = cohort_rows(root)
    return {
        "scope": list(SCOPES), "survey": scan, "cohortReport": rows,
        "boundAttempts": 0, "unboundAttempts": 0, "spans": 0,
        "identityRetention": {"overBoundRecords": _rate(0, 0), "unboundCount": 0,
                              "status": "not measurable on committed records"},
        "outcomeClassRetention": {"spanLevel": _rate(0, 0), "reportRowLevel": rows.get("rowOutcomeClassRetention")},
        "redaction": {"status": "not measurable: no span output bytes",
                      "contentFieldsInSpans": None},
        "conformanceGapRate": {"spansWithGap": _rate(0, 0), "status": "not measurable: no spans"},
        "procedure004Precondition": {
            "atLeastOneBoundAttempt": False,
            "result": "fails on the committed SPEC-048/049 set (no journal, observation, registration "
                      "or per-attempt report record is committed under the scope)"},
        "verdict": "not measurable on committed records (negative or inconclusive, not tuned away)"}


def supplementary_b(root: Path) -> dict:
    """Converter-format records outside SPEC-048/049: SPEC-080 fixture and SPEC-072 records."""
    journal = "tests/fixtures/spec080-heldout-workspace/runs/last/journal/attempt-1.start.json"
    report = "tests/fixtures/spec080-heldout-workspace/reports/evaluation.json"
    reg72 = "specs/072-lightning-prompt-optimization/evidence/heldout-registration.json"
    rep72 = "specs/072-lightning-prompt-optimization/evidence/heldout-evaluation-record.json"
    start, _ = committed_json(root, journal)
    rep80, _ = committed_json(root, report)
    rows = rep80.get("rows", [])
    ids = {row.get("attemptId") for row in rows}
    committed_hashes = {sha256(_git(root, "show", f"HEAD:{n}")).hexdigest()
                        for n in committed_files(root, ("specs", "tests/fixtures"))
                        if n.endswith(".json")}
    rep72_value, _ = committed_json(root, rep72)
    return {
        "label": "outside SPEC-048/049; supplementary only",
        "spec080": {"journalStartRecords": 1, "attemptId": start["attemptId"], "reportRows": len(rows),
                    "attemptIdMatchesAReportRow": start["attemptId"] in ids,
                    "registrationOfReportCommitted": rep80["registrationSha256"] in committed_hashes},
        "spec072": {"registrationRecords": 1, "reportHasRows": "rows" in rep72_value,
                    "reportRegistrationMatchesCommittedRegistration":
                        rep72_value["registrationSha256"] == sha256(_git(root, "show", f"HEAD:{reg72}")).hexdigest()},
        "boundAttempts": 0,
        "status": "not run: no committed attempt binds to a report row with a committed registration "
                  "(the SPEC-080 journal attempt id matches no row and its registration is not committed; "
                  "the SPEC-072 report has no rows), so the four rates are undefined here"}


# --- synthetic fixtures through the real converter -----------------------------------------


def _h(char: str) -> str:
    return char * 64


CANARIES = ("CANARY-prompt-9c1f", "CANARY-path-/Users/alice/secret", "CANARY-host-alice-mbp",
            "CANARY-tool-args-rm-rf", "CANARY-user-alice@example.invalid")


def _journal(attempt: str, at: int, end: tuple | None, canary: str, observation=None) -> otel.JournalAttempt:
    start = {"kind": "start", "attemptId": attempt, "at": at, "manifestSha256": _h("1"),
             "fixtureSha256": canary, "reservationId": canary + "-reservation"}
    end_record = None
    if end is not None:
        kind, state, when = end
        end_record = {"kind": kind, "attemptId": attempt, "at": when, "state": state}
        if kind == "reconciled":
            end_record["outcome"] = "unknown"
    return otel.JournalAttempt(attempt_id=attempt, start=start,
                               start_sha256=sha256(attempt.encode()).hexdigest(),
                               end=end_record, observation=observation)


def _observation(attempt: str, canary: str) -> dict:
    events = [{"seq": 0, "kind": "tool", "name": canary, "path": canary},
              {"seq": 1, "kind": "message", "text": canary}]
    return {"attemptId": attempt, "terminal": "completed", "events": events,
            "loss": {"missingSeq": [], "duplicateSeq": [], "malformedEvents": 0,
                     "transportErrors": [], "terminalEvents": 1}}


def _trial(trial_id: str, attempts: list[dict], canary: str) -> otel.TrialRecord:
    record = {"trialId": trial_id, "note": canary, "attempts": attempts}
    return otel.TrialRecord(record=record, sha256=sha256(trial_id.encode()).hexdigest())


def _attempt(n: int, outcome: str, sub: str, canary: str) -> dict:
    return {"attempt": n, "outcome": outcome, "infraSubclass": sub,
            "startedAt": "2026-11-25T10:00:00Z", "elapsedSeconds": 12.5, "workspaceId": canary}


def synthetic_fixtures() -> dict:
    cells = [("a-correct", "A", "correct"), ("a-incorrect", "C", "incorrect"),
             ("a-ungraded", "A", "ungraded"), ("a-notcompleted", "C", "not-completed")]
    arms = {"A": _h("c"), "C": _h("d")}
    attempts = [_journal(name, 1_764_000_000 + i, ("terminal", "completed", 1_764_000_030 + i),
                         CANARIES[i % len(CANARIES)], _observation(name, CANARIES[(i + 1) % len(CANARIES)]))
                for i, (name, _, _) in enumerate(cells)]
    attempts.append(_journal("a-unbound", 1_764_000_100, ("reconciled", "interrupted", 1_764_000_200), CANARIES[0]))
    attempts.append(_journal("a-open", 1_764_000_300, None, CANARIES[1]))
    evaluation = otel.Evaluation(
        registration_sha256=_h("e"), profile_sha256=_h("b"), arms=arms,
        cells=[{"attemptId": n, "arm": arm, "outcome": out} for n, arm, out in cells]
        + [{"attemptId": None, "arm": "A", "outcome": "not-attempted"}])
    subs = otel.INFRA_SUBCLASSES
    trials = [_trial("trial-pass", [_attempt(1, "pass", "not-applicable", CANARIES[2])], CANARIES[3]),
              _trial("trial-fail", [_attempt(1, "fail", "not-applicable", CANARIES[2])], CANARIES[3])]
    trials += [_trial(f"trial-{sub}", [_attempt(1, "infra-error", sub, CANARIES[4])], CANARIES[3]) for sub in subs]
    expected = {"bound": {n: (arms[arm], out) for n, arm, out in cells}}
    return {"journal_attempts": attempts, "evaluations": [evaluation], "trials": trials, "expected": expected}


def _attrs(span: Mapping[str, Any]) -> dict:
    out = {}
    for item in span["attributes"]:
        (kind, raw), = item["value"].items()
        out[item["key"]] = ([v["stringValue"] for v in raw["values"]] if kind == "arrayValue"
                            else int(raw) if kind == "intValue" else raw)
    return out


def measure(fixtures: Mapping[str, Any], canaries: Sequence[str] = CANARIES) -> dict:
    """Run the converter twice and compute the four H1 rates over ``fixtures``."""
    kwargs = {k: fixtures[k] for k in ("journal_attempts", "evaluations", "trials")}
    data, report = otel.convert(service_version=SERVICE_VERSION, **kwargs)
    again, _ = otel.convert(service_version=SERVICE_VERSION, **kwargs)
    doc = json.loads(data)
    spans = [s for rs in doc["resourceSpans"] for ss in rs["scopeSpans"] for s in ss["spans"]]
    agents = [(s, _attrs(s)) for s in spans]
    agent_spans = [(s, a) for s, a in agents if a["gen_ai.operation.name"] == "invoke_agent"]
    ids = {a["agent_braid.source_sha256"]: (s, a) for s, a in agent_spans}
    bound_expected = fixtures["expected"]["bound"]
    identity_ok = outcome_ok = 0
    for name, (candidate, outcome) in bound_expected.items():
        _, a = ids["sha256:" + sha256(name.encode()).hexdigest()]
        identity_ok += a.get("gen_ai.agent.version") == "sha256:" + candidate
        outcome_ok += a["agent_braid.outcome"] == outcome
    unbound_flagged = sum(1 for s, a in agent_spans if "gen_ai.agent.version" not in a
                          and "agent.version" in a.get("agent_braid.conformance_gaps", []))
    unbound_with_value = sum(1 for s, a in agent_spans if "gen_ai.agent.version" not in a
                             and "agent.version" not in a.get("agent_braid.conformance_gaps", []))
    trial_expected = {"pass": ("correct", False), "fail": ("incorrect", False)}
    trial_total = trial_ok = infra_total = infra_ok = 0
    trial_spans = [(s, a) for s, a in agent_spans if a["agent_braid.source_sha256"][7:]
                   in {t.sha256 for t in fixtures["trials"]}]
    by_source = {t.sha256: t.record["attempts"][0] for t in fixtures["trials"]}
    for span, a in trial_spans:
        item = by_source[a["agent_braid.source_sha256"][7:]]
        trial_total += 1
        if item["outcome"] == "infra-error":
            infra_total += 1
            infra_ok += (a["agent_braid.outcome"] == "infra-error" and span.get("status", {}).get("code") == 2
                         and a.get("error.type") == otel.ERROR_TYPES[item["infraSubclass"]])
            trial_ok += a["agent_braid.outcome"] == "infra-error"
        else:
            want, _ = trial_expected[item["outcome"]]
            trial_ok += a["agent_braid.outcome"] == want and "status" not in span
    text = data.decode()
    leaked = [c for c in canaries if c in text]
    with_gap = sum(1 for _, a in agents if a.get("agent_braid.conformance_gaps"))
    return {
        "spans": report["spans"], "byteIdenticalRepeat": data == again,
        "boundAttempts": report["boundAttempts"], "unboundAttempts": report["unboundAttempts"],
        "identityRetention": {"overBoundRecords": _rate(identity_ok, len(bound_expected)),
                              "unboundCount": report["unboundAttempts"],
                              "unboundFlaggedWithoutSubstitute": unbound_flagged,
                              "unboundWithValueOrUnflagged": unbound_with_value},
        "outcomeClassRetention": {"boundJournalAttempts": _rate(outcome_ok, len(bound_expected)),
                                  "trialAttempts": _rate(trial_ok, trial_total),
                                  "infraErrorSeparation": _rate(infra_ok, infra_total)},
        "redaction": {"canariesSeeded": len(canaries), "canariesFoundInOutput": len(leaked),
                      "droppedAttributes": report["droppedAttributes"],
                      "scoreOrVerdictKeys": sum(1 for _, a in agents
                                                if any("score" in k or "verdict" in k for k in a))},
        "conformanceGapRate": {"spansWithGap": _rate(with_gap, len(agents)), "gapCounts": report["gaps"]},
        "executionAuthorization": False}


def synthetic_c() -> dict:
    result = measure(synthetic_fixtures())
    result["label"] = "synthetic test fixtures, not committed SPEC-048/049 records"
    return result


# --- captured records (T016 amendment, 2026-12-13) -----------------------------------------
# Reads a directory written by scripts/har_otel_capture.py and evaluates the registered H1
# criterion (evidence/h1-real-registration-20261213.json) on it. The criterion block is read
# nowhere here: the constants below restate it and the registration file stays unedited.

REGISTERED_MINIMUM_BOUND = 20
REGISTERED_RETENTION = 1.0


def fixtures_from_records(records: Sequence[Mapping[str, Any]]) -> dict:
    """Rebuild converter inputs from redacted records; nothing beyond the allowlisted fields."""
    by_kind: dict[str, list[Mapping[str, Any]]] = {}
    for record in records:
        by_kind.setdefault(record["kind"], []).append(record)
    ends = {r["fields"]["attemptId"]: r for r in by_kind.get("journal-end", [])}
    observed = {r["fields"]["attemptId"]: r for r in by_kind.get("observation", [])}
    attempts = []
    for record in by_kind.get("journal-start", []):
        f = record["fields"]
        end = ends.get(f["attemptId"])
        seen = observed.get(f["attemptId"])
        attempts.append(otel.JournalAttempt(
            attempt_id=f["attemptId"],
            start={"attemptId": f["attemptId"], "manifestSha256": f["manifestSha256"], "at": f["at"]},
            start_sha256=record["sourceSha256"],
            end=None if end is None else {"kind": end["fields"]["endKind"], "attemptId": f["attemptId"],
                                          "at": end["fields"]["at"], "state": end["fields"]["state"]},
            observation=None if seen is None else {
                "terminal": seen["fields"]["terminal"],
                "events": [{"kind": "tool"}] * seen["fields"]["toolEventCount"],
                "loss": {"missingSeq": [0] * seen["fields"]["loss"]["missingSeqCount"],
                         "duplicateSeq": [0] * seen["fields"]["loss"]["duplicateSeqCount"],
                         "transportErrors": [""] * seen["fields"]["loss"]["transportErrorCount"],
                         "malformedEvents": seen["fields"]["loss"]["malformedEvents"]}}))
    registrations = {r["sourceSha256"]: r["fields"] for r in by_kind.get("registration", [])}
    evaluations = []
    for record in by_kind.get("report", []):
        registration = registrations.get(record["fields"]["registrationSha256"])
        if registration is not None:
            evaluations.append(otel.Evaluation(
                registration_sha256=record["fields"]["registrationSha256"],
                profile_sha256=registration["profileSha256"], arms=dict(registration["arms"]),
                cells=list(record["fields"]["rows"])))
    trials = [otel.TrialRecord(record={"attempts": r["fields"]["attempts"]}, sha256=r["sourceSha256"])
              for r in by_kind.get("trial", [])]
    return {"journal_attempts": attempts, "evaluations": evaluations, "trials": trials}


def measure_records(records: Sequence[Mapping[str, Any]], *, minimum: int = REGISTERED_MINIMUM_BOUND) -> dict:
    """The four H1 rates on captured records, expected values taken straight from the records."""
    fixtures = fixtures_from_records(records)
    try:
        data, report = otel.convert(service_version=SERVICE_VERSION, **fixtures)
    except otel.OtelError as exc:
        return {"verdict": "conversion refused (a miss, reported not adjusted)", "reason": exc.reason,
                "executionAuthorization": False}
    doc = json.loads(data)
    spans = [(s, _attrs(s)) for rs in doc["resourceSpans"] for ss in rs["scopeSpans"] for s in ss["spans"]]
    agents = [(s, a) for s, a in spans if a["gen_ai.operation.name"] == "invoke_agent"]
    by_source: dict[str, list] = {}
    for s, a in agents:
        by_source.setdefault(a["agent_braid.source_sha256"][7:], []).append((s, a))
    starts = {a.attempt_id: a for a in fixtures["journal_attempts"]}
    expected = {}
    for evaluation in fixtures["evaluations"]:
        for cell in evaluation.cells:
            if cell["outcome"] != "not-attempted" and cell["attemptId"] in starts:
                expected[cell["attemptId"]] = (evaluation.profile_sha256, evaluation.arms[cell["arm"]],
                                               cell["outcome"])
    identity_ok = outcome_ok = 0
    for name, (profile, candidate, outcome) in expected.items():
        matches = by_source.get(starts[name].start_sha256, [])
        a = matches[0][1] if len(matches) == 1 else {}
        identity_ok += (a.get("gen_ai.agent.version") == "sha256:" + candidate
                        and a.get("gen_ai.agent.id") == "sha256:" + profile)
        outcome_ok += a.get("agent_braid.outcome") == outcome
    trial_total = trial_ok = infra_total = infra_ok = 0
    for trial in fixtures["trials"]:
        got = [(a["agent_braid.outcome"], a.get("error.type"), s.get("status", {}).get("code"))
               for s, a in by_source.get(trial.sha256, [])]
        want = []
        for item in trial.record["attempts"]:
            outcome = otel.TRIAL_OUTCOMES[item["outcome"]]
            infra = outcome == "infra-error"
            want.append((outcome, otel.ERROR_TYPES[item["infraSubclass"]] if infra else None,
                         otel.STATUS_ERROR if infra else None))
            infra_total += infra
        trial_total += len(want)  # every captured attempt has a start time (capture schema)
        if sorted(got, key=str) == sorted(want, key=str):
            trial_ok += len(want)
            infra_ok += sum(1 for w in want if w[0] == "infra-error")
    dropped = report["droppedAttributes"]
    bound = report["boundAttempts"]
    identity = _rate(identity_ok, len(expected))
    outcome_rate = _rate(outcome_ok, len(expected))
    holds = (bound >= minimum and len(expected) == bound and dropped == 0
             and identity["rate"] == REGISTERED_RETENTION and outcome_rate["rate"] == REGISTERED_RETENTION)
    if bound < minimum:
        verdict = "inconclusive: fewer than the registered minimum of bound attempts (not a pass)"
    else:
        verdict = "H1 holds on the supplied records" if holds else "H1 does not hold on the supplied records (a miss, not adjusted)"
    return {
        "criterion": {"source": "evidence/h1-real-registration-20261213.json (not read here; restated)",
                      "minimumBoundAttempts": minimum, "identityRetention": "100 %",
                      "outcomeClassRetention": "100 %", "contentFields": 0},
        "records": {kind: sum(1 for r in records if r["kind"] == kind) for kind in sorted({r["kind"] for r in records})},
        "boundAttempts": bound, "unboundAttempts": report["unboundAttempts"], "spans": report["spans"],
        "identityRetention": {"overBoundRecords": identity, "unboundCount": report["unboundAttempts"]},
        "outcomeClassRetention": {"boundJournalAttempts": outcome_rate,
                                  "trialAttempts": _rate(trial_ok, trial_total),
                                  "infraErrorSeparation": _rate(infra_ok, infra_total)},
        "contentFields": {"droppedAttributesAtConversion": dropped,
                          "recordsCarryOnlyAllowlistedFields": True},
        "conformanceGapRate": {"gapCounts": report["gaps"]},
        "verdict": verdict, "provenance": "unknown to this script: real only if the owner produced the "
                                          "records from native attempts after the SPEC-065 re-qualification",
        "executionAuthorization": False}


def run_records(directory: Path) -> dict:
    from scripts import har_otel_capture as capture
    return {"format": "braid-har-h1-records-report/v0.1", "task": "T016",
            "measurement": measure_records(capture.read_records(directory)), "executionAuthorization": False}


def run(root: Path) -> dict:
    head = _git(root, "rev-parse", "HEAD").decode().strip()
    return {"format": "braid-har-task-evidence/v0.1", "task": "T012", "baseCommit": head,
            "committedSpec048And049": committed_a(root),
            "supplementarySpec080AndSpec072": supplementary_b(root),
            "syntheticTestFixtures": synthetic_c(), "executionAuthorization": False}


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--records", type=Path, default=None,
                        help="directory written by scripts/har_otel_capture.py (T016 amendment)")
    args = parser.parse_args(argv)
    if args.records is not None:
        try:
            result = run_records(args.records)
        except Exception as exc:  # sanitized: a reason code, never a value
            reason = getattr(exc, "reason", "records-unreadable")
            print(json.dumps({"refused": reason, "executionAuthorization": False}))
            return 2
    else:
        result = run(args.root)
    print(json.dumps(result, indent=2, sort_keys=True, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
