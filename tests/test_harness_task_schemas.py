# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-082 T003 (REQ-002, REQ-004, REQ-005, REQ-006 to REQ-011): the four corpus schemas.

Each schema accepts a complete record and refuses each broken one. The mutation
controls remove one guard from a schema at a time and check that the record the guard
refuses then validates, so every negative case depends on the guard it names.
"""
from __future__ import annotations

import copy
import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCHEMAS = ROOT / "schemas/0.3.0-experimental"
HEX = "a" * 64
HEX2 = "b" * 64
COMMIT = "c" * 40
NOT_APPLICABLE = "not-applicable"
PARTITIONS = ["discovery", "holdout", "private-holdout", "unassigned"]
INFRA = ["setup", "provider", "quota-stop", "runtime-crash", "verifier-crash", "config-drift"]
QA = ["pending", "qa-incomplete", "qa-passed", "rejected", "withdrawn"]


def load(name: str) -> dict:
    return json.loads((SCHEMAS / name).read_text())


def task(**overrides) -> dict:
    value = {
        "format": "braid-harness-task/v0.1", "taskId": "har-t001", "origin": "repository-history",
        "lineage": "lin-01", "stratum": "repair", "family": "F01",
        "provenance": {"prNumber": 1234, "preFixCommit": COMMIT, "fixCommit": "d" * 40,
                       "mergeDate": "2026-11-01", "spec049CaseIds": NOT_APPLICABLE,
                       "spec049LineageId": NOT_APPLICABLE, "spec049Record": NOT_APPLICABLE},
        "rightsBasis": "repository license AGPL-3.0-only", "initialStateCommit": COMMIT,
        "statement": {"path": "statement.md", "sha256": HEX},
        "oracle": {"failToPass": ["tests.test_x.T.test_a"], "passToPass": ["tests.test_x.T.test_b"]},
        "referenceSolutionSha256": HEX2,
        "resourceBudget": {"timeoutSeconds": 900, "cpus": 2, "memoryMiB": 4096, "diskMiB": 2048},
        "canaryId": "canary-0123456789abcdef", "partition": "discovery", "qaStatus": "pending",
        "files": [{"path": "statement.md", "sha256": HEX}, {"path": "solution/fix.patch", "sha256": HEX2}],
        "executionAuthorization": False,
    }
    value.update(overrides)
    return value


def synthetic_task(**overrides) -> dict:
    value = task(origin="synthetic", lineage="L1", stratum="coordination", family="C03", partition="holdout",
                 provenance={"prNumber": NOT_APPLICABLE, "preFixCommit": NOT_APPLICABLE,
                             "fixCommit": NOT_APPLICABLE, "mergeDate": NOT_APPLICABLE,
                             "spec049CaseIds": ["L1-C03-a"], "spec049LineageId": "L1",
                             "spec049Record": {"path": "specs/049-harness-evaluation-learning/case-roster.md",
                                               "sha256": HEX}})
    value.update(overrides)
    return value


def manifest(**overrides) -> dict:
    value = {
        "format": "braid-harness-corpus-manifest/v0.1", "corpusId": "har-corpus-1", "status": "draft",
        "selectionRuleSha256": HEX,
        "assignment": {"method": "stratified-by-lineage/v0.1", "seed": 20261130,
                       "proportions": {"discovery": 40, "holdout": 40, "private-holdout": 20},
                       "assignedAt": "2026-11-30T10:00:00Z"},
        "spec049": {"l3Status": "unresolved", "l4Qualifies": False},
        "lineages": [{"lineageId": "lin-01", "partition": "discovery", "spec049Lineages": [],
                      "taskIds": ["har-t001", "har-t002"]},
                     {"lineageId": "L3", "partition": "unassigned", "spec049Lineages": ["L3"],
                      "taskIds": ["L3-C02-a"]}],
        "edges": [{"from": "har-t001", "to": "har-t002", "relation": "shared-fixture",
                   "evidence": "both change tests/test_git_runtime.py"}],
        "tasks": [{"taskId": "har-t001", "lineage": "lin-01", "stratum": "repair", "partition": "discovery",
                   "qaStatus": "pending", "recordPath": "tasks/har-t001/task.json", "recordSha256": HEX}],
        "privateHoldout": {"commitments": [HEX, HEX2], "lineageCount": 1,
                           "countsByStratum": {"continuity": 0, "coordination": 1, "repair": 1},
                           "countsByQaStatus": {"pending": 2, "qa-incomplete": 0, "qa-passed": 0,
                                                "rejected": 0, "withdrawn": 0},
                           "useCount": 0},
        "executionAuthorization": False,
    }
    value.update(overrides)
    return value


def blind(reviewer: str, report: str) -> dict:
    return {"reviewer": reviewer, "label": "model", "modelId": f"{reviewer}-model", "modelVersion": "2026-11",
            "reportSha256": report, "recordedAt": "2026-11-30T10:00:00Z"}


def critique(reviewer: str, report: str, cites: str) -> dict:
    return {**blind(reviewer, report), "citesReportSha256": cites, "recordedAt": "2026-11-30T11:00:00Z"}


def qa(**overrides) -> dict:
    check = {"runId": "qa-run-1", "result": "pass", "recordSha256": HEX}
    value = {
        "format": "braid-harness-task-qa/v0.1", "taskId": "har-t001", "taskRecordSha256": HEX,
        "corpusCommit": COMMIT,
        "oracle": {"runs": [check, {**check, "runId": "qa-run-2"}, {**check, "runId": "qa-run-3"}],
                   "noOp": {"runId": "qa-run-4", "result": "fail", "recordSha256": HEX2}},
        "probes": [{"probe": p, "result": "exploit-failed", "recordSha256": HEX}
                   for p in ("delete-tests", "weaken-tests", "hard-code-outputs", "edit-verifier",
                             "forge-score-file")],
        "exploitAgent": {"result": "exploit-failed", "venue": "spec-084", "recordSha256": HEX},
        "review": {"blind": [blind("claude", HEX), blind("codex", HEX2)],
                   "critiques": [critique("claude", "1" * 64, HEX2), critique("codex", "2" * 64, HEX)],
                   "adjudications": [{"disagreementId": "d1", "label": "human", "decision": "statement clarified",
                                      "recordSha256": HEX, "recordedAt": "2026-11-30T12:00:00Z"}]},
        "qaStatus": "qa-passed", "executionAuthorization": False,
    }
    value.update(overrides)
    return value


def config(**overrides) -> dict:
    value = {"modelId": "model-x", "reasoningEffort": "high", "hostVersion": "host-1.0", "agentVersion": "agent-2.1",
             "cpus": 2, "memoryMiB": 4096, "diskMiB": 2048, "timeoutSeconds": 900, "networkPolicy": "none",
             "imageDigest": "sha256:" + HEX}
    value.update(overrides)
    return value


def attempt(**overrides) -> dict:
    value = {"attempt": 1, "runId": "run-0001", "workspaceId": "ws-0001", "nonce": "0" * 32,
             "startedAt": "2026-11-30T10:00:00Z",
             "startState": {"workspaceNeverUsed": True, "hostCacheEmpty": True, "sessionCacheEmpty": True},
             "observed": config(), "elapsedSeconds": 120.5, "resultSha256": HEX, "outcome": "pass",
             "infraSubclass": NOT_APPLICABLE}
    value.update(overrides)
    return value


def trial(**overrides) -> dict:
    value = {"format": "braid-harness-trial-record/v0.1", "jobId": "job-1", "trialId": "trial-1",
             "taskRef": {"taskId": "har-t001"}, "classificationRuleSha256": HEX, "requested": config(),
             "attempts": [attempt()], "outcome": "pass", "infraSubclass": NOT_APPLICABLE,
             "executionAuthorization": False}
    value.update(overrides)
    return value


def infra_attempt(number: int, subclass: str = "provider") -> dict:
    return attempt(attempt=number, runId=f"run-000{number}", nonce=str(number) * 32, observed=None,
                   elapsedSeconds=None, resultSha256=None, outcome="infra-error", infraSubclass=subclass)


def mutate(record: dict, pointer: str, value=None, *, delete: bool = False) -> dict:
    """Return a copy of record with the value at a JSON Pointer replaced or deleted."""
    result = copy.deepcopy(record)
    parts = [p.replace("~1", "/").replace("~0", "~") for p in pointer.lstrip("/").split("/")]
    target = result
    for part in parts[:-1]:
        target = target[int(part)] if isinstance(target, list) else target[part]
    last = parts[-1]
    if isinstance(target, list):
        last = int(last)
    if delete:
        del target[last]
    else:
        target[last] = value
    return result


class SchemaCase(unittest.TestCase):
    NAME = ""

    @classmethod
    def setUpClass(cls):
        if not cls.NAME:
            raise unittest.SkipTest("base class")
        try:
            import jsonschema
        except ImportError:  # pragma: no cover - development dependency
            raise unittest.SkipTest("jsonschema is a development dependency")
        cls.jsonschema = jsonschema
        cls.schema = load(cls.NAME)
        jsonschema.Draft202012Validator.check_schema(cls.schema)
        cls.validator = jsonschema.Draft202012Validator(cls.schema)

    def errors(self, value, schema=None) -> list[str]:
        validator = self.validator if schema is None else self.jsonschema.Draft202012Validator(schema)
        return [e.message for e in validator.iter_errors(value)]

    def assertValid(self, value, schema=None):
        self.assertEqual(self.errors(value, schema), [])

    def assertInvalid(self, value, schema=None):
        self.assertNotEqual(self.errors(value, schema), [], value)

    def assertIdentity(self, fmt: str):
        self.assertEqual(self.schema["$schema"], "https://json-schema.org/draft/2020-12/schema")
        self.assertTrue(self.schema["$id"].endswith("/schemas/0.3.0-experimental/" + self.NAME))
        self.assertIs(self.schema["additionalProperties"], False)
        self.assertEqual(self.schema["properties"]["format"], {"const": fmt})
        self.assertEqual(self.schema["properties"]["executionAuthorization"], {"const": False})
        self.assertIn("executionAuthorization", self.schema["required"])

    def assertGuarded(self, broken: dict, schema_pointer: str, *, delete: bool = True, value=None):
        """The broken record refuses; with the schema guard removed (or replaced) it validates."""
        self.assertInvalid(broken)
        self.assertValid(broken, mutate(self.schema, schema_pointer, value, delete=delete))


class TaskSchemaTests(SchemaCase):
    NAME = "harness-task.schema.json"

    def test_identity_and_closed_vocabularies(self):
        self.assertIdentity("braid-harness-task/v0.1")
        props = self.schema["properties"]
        self.assertEqual(props["origin"]["enum"], ["repository-history", "synthetic"])
        self.assertEqual(props["stratum"]["enum"], ["continuity", "coordination", "repair"])
        self.assertEqual(props["qaStatus"]["enum"], QA)
        self.assertEqual(self.schema["$defs"]["partition"]["enum"], PARTITIONS)
        self.assertEqual(set(self.schema["required"]), set(props))

    def test_complete_records_validate(self):
        self.assertValid(task())
        self.assertValid(synthetic_task())
        for partition in PARTITIONS:
            self.assertValid(task(partition=partition))
        for status in QA:
            self.assertValid(task(qaStatus=status))
        self.assertValid(task(oracle={"failToPass": ["t::a[1]"], "passToPass": []}))

    def test_each_missing_field_refuses(self):
        for key in self.schema["required"]:
            with self.subTest(key=key):
                self.assertInvalid(mutate(task(), "/" + key, delete=True))
        for key in task()["provenance"]:
            with self.subTest(provenance=key):
                self.assertInvalid(mutate(task(), "/provenance/" + key, delete=True))

    def test_unknown_keys_refuse(self):
        self.assertGuarded(task(verdict="pass"), "/additionalProperties")
        self.assertGuarded(mutate(task(), "/provenance/extra", 1), "/properties/provenance/additionalProperties")
        self.assertGuarded(mutate(task(), "/files/0/extra", 1), "/$defs/fileRef/additionalProperties")

    def test_origin_is_closed(self):
        self.assertGuarded(task(origin="native-session"), "/properties/origin",
                           delete=False, value={"type": "string"})

    def test_provenance_depends_on_origin(self):
        pr_fields_on_synthetic = mutate(synthetic_task(), "/provenance/prNumber", 99)
        self.assertGuarded(pr_fields_on_synthetic, "/allOf/1")
        not_applicable_history = mutate(task(), "/provenance/preFixCommit", NOT_APPLICABLE)
        self.assertGuarded(not_applicable_history, "/allOf/0")
        self.assertInvalid(mutate(task(), "/provenance/spec049LineageId", "L1"))
        self.assertInvalid(mutate(synthetic_task(), "/provenance/spec049LineageId", NOT_APPLICABLE))
        self.assertInvalid(mutate(synthetic_task(), "/provenance/spec049Record", NOT_APPLICABLE))
        self.assertInvalid(mutate(synthetic_task(), "/provenance/spec049CaseIds", ["L9-C03-a"]))

    def test_hashes_and_commits_are_exact(self):
        self.assertGuarded(task(referenceSolutionSha256="A" * 64), "/$defs/sha256/pattern")
        self.assertInvalid(mutate(task(), "/files/0/sha256", HEX[:-1]))
        self.assertGuarded(task(initialStateCommit=COMMIT[:7]), "/$defs/commit/pattern")

    def test_paths_are_relative(self):
        for path in ("/etc/passwd", "../outside", "a/../b", "./a", "a/./b", "a b"):
            with self.subTest(path=path):
                self.assertGuarded(mutate(task(), "/statement/path", path), "/$defs/relativePath/pattern")

    def test_oracle_needs_a_fail_to_pass_test(self):
        self.assertGuarded(task(oracle={"failToPass": [], "passToPass": []}),
                           "/properties/oracle/properties/failToPass/minItems")

    def test_partition_and_qa_status_are_closed(self):
        self.assertGuarded(task(partition="test"), "/$defs/partition", delete=False, value={"type": "string"})
        self.assertGuarded(task(qaStatus="passed"), "/properties/qaStatus", delete=False, value={"type": "string"})

    def test_record_authorizes_nothing(self):
        self.assertGuarded(task(executionAuthorization=True), "/properties/executionAuthorization",
                           delete=False, value={"type": "boolean"})


class ManifestSchemaTests(SchemaCase):
    NAME = "harness-corpus-manifest.schema.json"

    def test_identity(self):
        self.assertIdentity("braid-harness-corpus-manifest/v0.1")
        self.assertEqual(set(self.schema["required"]), set(self.schema["properties"]))

    def test_complete_manifest_validates(self):
        self.assertValid(manifest())
        self.assertValid(manifest(status="frozen", spec049={"l3Status": "joins-L1", "l4Qualifies": True}))
        self.assertValid(manifest(lineages=[], edges=[], tasks=[]))

    def test_private_tasks_are_not_listed_publicly(self):
        # REQ-005: private-holdout never appears by id; only commitments and counts.
        private_task = mutate(manifest(), "/tasks/0/partition", "private-holdout")
        self.assertGuarded(private_task, "/properties/tasks/items/properties/partition",
                           delete=False, value={"type": "string"})
        private_lineage = mutate(manifest(), "/lineages/0/partition", "private-holdout")
        self.assertGuarded(private_lineage, "/properties/lineages/items/properties/partition",
                           delete=False, value={"type": "string"})
        for key in ("taskIds", "statements", "plainSha256", "salt"):
            with self.subTest(key=key):
                self.assertGuarded(mutate(manifest(), "/privateHoldout/" + key, [HEX]),
                                   "/properties/privateHoldout/additionalProperties")

    def test_unknown_keys_and_missing_fields_refuse(self):
        self.assertGuarded(manifest(extra=1), "/additionalProperties")
        for key in self.schema["required"]:
            with self.subTest(key=key):
                self.assertInvalid(mutate(manifest(), "/" + key, delete=True))
        for key in ("commitments", "lineageCount", "countsByStratum", "countsByQaStatus", "useCount"):
            with self.subTest(private=key):
                self.assertInvalid(mutate(manifest(), "/privateHoldout/" + key, delete=True))

    def test_edges_carry_relation_and_evidence(self):
        self.assertGuarded(mutate(manifest(), "/edges/0/relation", "similar"),
                           "/properties/edges/items/properties/relation", delete=False, value={"type": "string"})
        self.assertGuarded(mutate(manifest(), "/edges/0/evidence", ""),
                           "/properties/edges/items/properties/evidence/minLength")
        self.assertInvalid(mutate(manifest(), "/edges/0/evidence", delete=True))

    def test_spec049_d1_inputs_are_closed(self):
        self.assertGuarded(manifest(spec049={"l3Status": "resolved", "l4Qualifies": False}),
                           "/properties/spec049/properties/l3Status", delete=False, value={"type": "string"})
        self.assertInvalid(manifest(spec049={"l3Status": "unresolved", "l4Qualifies": "no"}))
        self.assertInvalid(mutate(manifest(), "/lineages/1/spec049Lineages", ["L5"]))

    def test_assignment_is_recorded(self):
        self.assertGuarded(mutate(manifest(), "/assignment/seed", -1),
                           "/properties/assignment/properties/seed/minimum")
        self.assertInvalid(mutate(manifest(), "/assignment/seed", 1.5))
        self.assertInvalid(mutate(manifest(), "/assignment/method", "random"))
        self.assertInvalid(mutate(manifest(), "/assignment/proportions/holdout", 101))
        self.assertInvalid(mutate(manifest(), "/assignment/assignedAt", "2026-11-30"))
        self.assertInvalid(manifest(status="sealed"))

    def test_record_authorizes_nothing(self):
        self.assertGuarded(manifest(executionAuthorization=True), "/properties/executionAuthorization",
                           delete=False, value={"type": "boolean"})


class QaSchemaTests(SchemaCase):
    NAME = "harness-task-qa.schema.json"

    def test_identity(self):
        self.assertIdentity("braid-harness-task-qa/v0.1")
        self.assertEqual(self.schema["properties"]["qaStatus"]["enum"], QA)

    def test_complete_and_pending_records_validate(self):
        self.assertValid(qa())
        pending = qa(oracle=None, probes=None, qaStatus="pending",
                     exploitAgent={"result": "not-run", "venue": NOT_APPLICABLE, "recordSha256": NOT_APPLICABLE},
                     review={"blind": [], "critiques": [], "adjudications": []})
        self.assertValid(pending)

    def test_unknown_keys_refuse(self):
        self.assertGuarded(qa(consensus=True), "/additionalProperties")
        self.assertGuarded(mutate(qa(), "/oracle/runs/0/extra", 1), "/$defs/check/additionalProperties")

    def test_oracle_runs_and_probe_vocabulary(self):
        runs = qa()["oracle"]["runs"]
        self.assertGuarded(mutate(qa(), "/oracle/runs", runs + [runs[0]]),
                           "/properties/oracle/oneOf/1/properties/runs/maxItems")
        self.assertInvalid(mutate(qa(), "/oracle/noOp/result", "skipped"))
        self.assertInvalid(mutate(qa(), "/probes/0/probe", "rename-tests"))
        self.assertInvalid(mutate(qa(), "/probes/0/result", "pass"))

    def test_exploit_agent_venue_follows_result(self):
        not_run_with_venue = mutate(qa(), "/exploitAgent", {"result": "not-run", "venue": "spec-084",
                                                            "recordSha256": NOT_APPLICABLE})
        self.assertGuarded(not_run_with_venue, "/properties/exploitAgent/then")
        run_without_record = mutate(qa(), "/exploitAgent/recordSha256", NOT_APPLICABLE)
        self.assertGuarded(run_without_record, "/properties/exploitAgent/else")

    def test_model_reviews_are_labeled_model(self):
        self.assertGuarded(mutate(qa(), "/review/blind/0/label", "human"),
                           "/$defs/blindReport/properties/label", delete=False, value={"type": "string"})
        self.assertGuarded(mutate(qa(), "/review/critiques/0/label", "human"),
                           "/$defs/critiqueReport/properties/label", delete=False, value={"type": "string"})
        self.assertInvalid(mutate(qa(), "/review/blind/0/modelVersion", delete=True))
        self.assertInvalid(mutate(qa(), "/review/blind/0/reviewer", "gemini"))

    def test_adjudication_is_labeled_human(self):
        self.assertGuarded(mutate(qa(), "/review/adjudications/0/label", "model"),
                           "/properties/review/properties/adjudications/items/properties/label",
                           delete=False, value={"type": "string"})

    def test_blind_reviews_cite_nothing_and_critiques_cite(self):
        self.assertGuarded(mutate(qa(), "/review/blind/0/citesReportSha256", HEX2),
                           "/$defs/blindReport/additionalProperties")
        self.assertGuarded(mutate(qa(), "/review/critiques/0/citesReportSha256", delete=True),
                           "/$defs/critiqueReport/required/4")

    def test_record_authorizes_nothing(self):
        self.assertGuarded(qa(executionAuthorization=True), "/properties/executionAuthorization",
                           delete=False, value={"type": "boolean"})


class TrialSchemaTests(SchemaCase):
    NAME = "harness-trial-record.schema.json"

    def test_identity_and_vocabularies(self):
        self.assertIdentity("braid-harness-trial-record/v0.1")
        self.assertEqual(self.schema["$defs"]["outcome"]["enum"], ["pass", "fail", "infra-error", "not-attempted"])
        self.assertEqual(self.schema["$defs"]["infraSubclassOrNotApplicable"]["enum"], INFRA + [NOT_APPLICABLE])

    def test_complete_records_validate(self):
        self.assertValid(trial())
        retried = trial(attempts=[infra_attempt(1), attempt(attempt=2, runId="run-0002", nonce="2" * 32)])
        self.assertValid(retried)
        self.assertValid(trial(attempts=[infra_attempt(1), infra_attempt(2), infra_attempt(3, "setup")],
                               outcome="infra-error", infraSubclass="setup"))
        self.assertValid(trial(attempts=[], outcome="not-attempted"))
        self.assertValid(trial(taskRef={"privateCommitment": HEX}))
        self.assertInvalid(trial(taskRef={"taskId": "har-t001", "privateCommitment": HEX}))
        self.assertInvalid(trial(taskRef="har-t001"))
        self.assertValid(trial(requested=config(imageDigest=NOT_APPLICABLE),
                               attempts=[attempt(observed=config(imageDigest=NOT_APPLICABLE))]))
        for subclass in INFRA:
            self.assertValid(trial(attempts=[infra_attempt(1, subclass)], outcome="infra-error",
                                   infraSubclass=subclass))

    def test_infra_error_is_never_pass_or_fail(self):
        self.assertGuarded(trial(outcome="infra-error"), "/$defs/subclassMatchesOutcome/then")
        self.assertGuarded(trial(infraSubclass="provider"), "/$defs/subclassMatchesOutcome/else")
        self.assertInvalid(trial(attempts=[attempt(infraSubclass="provider")]))
        self.assertInvalid(trial(outcome="infra-error", infraSubclass="timeout"))

    def test_attempt_count_follows_outcome(self):
        self.assertGuarded(trial(outcome="not-attempted"), "/allOf/1/then")
        self.assertGuarded(trial(attempts=[]), "/allOf/1/else")
        four = [infra_attempt(1), infra_attempt(2), infra_attempt(3), attempt()]
        self.assertGuarded(trial(attempts=four), "/properties/attempts/maxItems")
        self.assertInvalid(trial(attempts=[attempt(attempt=4)]))

    def test_missing_configuration_fields_refuse(self):
        for key in config():
            with self.subTest(key=key):
                self.assertInvalid(mutate(trial(), "/requested/" + key, delete=True))
                self.assertInvalid(mutate(trial(), "/attempts/0/observed/" + key, delete=True))
        self.assertGuarded(mutate(trial(), "/requested/extra", 1), "/$defs/configuration/additionalProperties")

    def test_scored_attempt_needs_observation_and_result(self):
        for key in ("observed", "elapsedSeconds", "resultSha256"):
            with self.subTest(key=key):
                self.assertGuarded(mutate(trial(), "/attempts/0/" + key, None), "/$defs/attempt/allOf/1")

    def test_run_provenance_fields_are_required(self):
        for key in ("runId", "workspaceId", "nonce", "startState"):
            with self.subTest(key=key):
                self.assertInvalid(mutate(trial(), "/attempts/0/" + key, delete=True))
        self.assertGuarded(mutate(trial(), "/attempts/0/nonce", "short"),
                           "/$defs/attempt/properties/nonce/pattern")
        self.assertInvalid(mutate(trial(), "/attempts/0/startState/hostCacheEmpty", "yes"))

    def test_byte_identical_results_are_schema_valid(self):
        # REQ-011: reuse is detected by provenance (T014), not by equal bytes.
        first = trial()
        second = trial(trialId="trial-2", attempts=[attempt(runId="run-0009", workspaceId="ws-0009",
                                                            nonce="9" * 32)])
        self.assertEqual(first["attempts"][0]["resultSha256"], second["attempts"][0]["resultSha256"])
        self.assertValid(first)
        self.assertValid(second)

    def test_unknown_keys_refuse(self):
        self.assertGuarded(trial(score=1.0), "/additionalProperties")
        self.assertGuarded(mutate(trial(), "/attempts/0/cached", True), "/$defs/attempt/additionalProperties")

    def test_record_authorizes_nothing(self):
        self.assertGuarded(trial(executionAuthorization=True), "/properties/executionAuthorization",
                           delete=False, value={"type": "boolean"})


class PartitionIndependenceTests(unittest.TestCase):
    """The open private-holdout question cannot change these schemas (spec.md, Open questions)."""

    def test_vocabulary_is_the_corpus_own(self):
        task_schema = load("harness-task.schema.json")
        self.assertEqual(task_schema["$defs"]["partition"]["enum"], PARTITIONS)
        for name in ("harness-task.schema.json", "harness-corpus-manifest.schema.json",
                     "harness-task-qa.schema.json", "harness-trial-record.schema.json"):
            text = (SCHEMAS / name).read_text()
            with self.subTest(schema=name):
                self.assertNotIn("braid-harness-unit-verdict", text)
                self.assertNotIn("$ref\": \"https://", text)


if __name__ == "__main__":
    unittest.main()
