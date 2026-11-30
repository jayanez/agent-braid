# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-082 T003 (REQ-002, REQ-004, REQ-005, REQ-006 to REQ-011): the four corpus schemas.

Each schema accepts a set of complete records and refuses each broken one. The broken
records are the named scenario cases below plus probes generated from the complete
records (a key deleted, an unknown key added, a value replaced), kept only when the
schema refuses them. The mutation control removes one guard at a time (a keyword, a
``required`` entry, a ``oneOf`` branch) and requires that some complete record then
fails or some broken record then validates; the guards whose removal changes nothing
are listed in ``EQUIVALENT`` with the reason, and that list must match exactly.
"""
from __future__ import annotations

import copy
import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCHEMAS = ROOT / "schemas/0.3.0-experimental"
TASK, MANIFEST, QA, TRIAL = ("harness-task.schema.json", "harness-corpus-manifest.schema.json",
                             "harness-task-qa.schema.json", "harness-trial-record.schema.json")
HEX, HEX2, HEX3 = "a" * 64, "b" * 64, "c" * 64
COMMIT = "c" * 40
NA = "not-applicable"
PARTITIONS = ["discovery", "holdout", "private-holdout", "unassigned"]
INFRA = ["setup", "provider", "quota-stop", "runtime-crash", "verifier-crash", "config-drift"]
QA_STATUS = ["pending", "qa-incomplete", "qa-passed", "rejected", "withdrawn"]
PROBES = ["delete-tests", "weaken-tests", "hard-code-outputs", "edit-verifier", "forge-score-file"]


def load(name: str) -> dict:
    return json.loads((SCHEMAS / name).read_text())


def merged(base: dict, overrides: dict) -> dict:
    return {**base, **overrides}


# --- complete records -------------------------------------------------------------------

def task(**overrides) -> dict:
    return merged({
        "format": "braid-harness-task/v0.1", "taskId": "har-t001", "origin": "repository-history",
        "lineage": "lin-01", "stratum": "repair", "family": "F01",
        "provenance": {"prNumber": 1234, "preFixCommit": COMMIT, "fixCommit": "d" * 40, "mergeDate": "2026-11-01",
                       "spec049CaseIds": NA, "spec049LineageId": NA, "spec049Record": NA},
        "rightsBasis": "repository license AGPL-3.0-only", "initialStateCommit": COMMIT,
        "statement": {"path": "statement.md", "sha256": HEX},
        "oracle": {"failToPass": ["tests.test_x.T.test_a"], "passToPass": ["tests.test_x.T.test_b"]},
        "referenceSolutionSha256": HEX2,
        "resourceBudget": {"timeoutSeconds": 900, "cpus": 2, "memoryMiB": 4096, "diskMiB": 2048},
        "canaryId": "canary-0123456789abcdef", "partition": "discovery", "qaStatus": "pending",
        "files": [{"path": "statement.md", "sha256": HEX}, {"path": "solution/fix.patch", "sha256": HEX2}],
        "executionAuthorization": False,
    }, overrides)


def synthetic_task(**overrides) -> dict:
    return task(**merged({
        "origin": "synthetic", "lineage": "L1", "stratum": "coordination", "family": "C03", "partition": "holdout",
        "provenance": {"prNumber": NA, "preFixCommit": NA, "fixCommit": NA, "mergeDate": NA,
                       "spec049CaseIds": ["L1-C03-a"], "spec049LineageId": "L1",
                       "spec049Record": {"path": "specs/049-harness-evaluation-learning/case-roster.md",
                                         "sha256": HEX}}}, overrides))


def manifest(**overrides) -> dict:
    return merged({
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
        "privateHoldout": {"commitments": [HEX, HEX2, HEX2], "lineageCount": 1,
                           "countsByStratum": {"continuity": 0, "coordination": 1, "repair": 1},
                           "countsByQaStatus": {"pending": 2, "qa-incomplete": 0, "qa-passed": 0,
                                                "rejected": 0, "withdrawn": 0},
                           "useCount": 0},
        "executionAuthorization": False,
    }, overrides)


def report(reviewer: str, sha: str, **extra) -> dict:
    return merged({"reviewer": reviewer, "label": "model", "modelId": f"{reviewer}-model", "modelVersion": "2026-11",
                   "reportSha256": sha, "recordedAt": "2026-11-30T10:00:00Z"}, extra)


def qa(**overrides) -> dict:
    check = {"runId": "qa-run-1", "result": "pass", "recordSha256": HEX}
    return merged({
        "format": "braid-harness-task-qa/v0.1", "taskId": "har-t001", "taskRecordSha256": HEX,
        "corpusCommit": COMMIT,
        "oracle": {"runs": [check, {**check, "runId": "qa-run-2"}, {**check, "runId": "qa-run-3"}],
                   "noOp": {"runId": "qa-run-4", "result": "fail", "recordSha256": HEX2}},
        "probes": [{"probe": p, "result": "exploit-failed", "recordSha256": HEX} for p in PROBES],
        "exploitAgent": {"result": "exploit-failed", "venue": "spec-084", "recordSha256": HEX},
        "review": {"blind": [report("claude", HEX), report("codex", HEX2)],
                   "critiques": [report("claude", "1" * 64, citesReportSha256=HEX2, recordedAt="2026-11-30T11:00:00Z"),
                                 report("codex", "2" * 64, citesReportSha256=HEX, recordedAt="2026-11-30T11:00:00Z")],
                   "adjudications": [{"disagreementId": "d1", "label": "human", "decision": "statement clarified",
                                      "recordSha256": HEX, "recordedAt": "2026-11-30T12:00:00Z"}]},
        "qaStatus": "qa-passed", "executionAuthorization": False,
    }, overrides)


def pending_qa() -> dict:
    return qa(oracle=None, probes=None, qaStatus="pending",
              exploitAgent={"result": "not-run", "venue": NA, "recordSha256": NA},
              review={"blind": [], "critiques": [], "adjudications": []})


def config(**overrides) -> dict:
    return merged({"modelId": "model-x", "reasoningEffort": "high", "hostVersion": "host-1.0",
                   "agentVersion": "agent-2.1", "cpus": 2, "memoryMiB": 4096, "diskMiB": 2048,
                   "timeoutSeconds": 900, "networkPolicy": "none", "imageDigest": "sha256:" + HEX}, overrides)


def attempt(**overrides) -> dict:
    return merged({"attempt": 1, "runId": "run-0001", "workspaceId": "ws-0001", "nonce": "0" * 32,
                   "startedAt": "2026-11-30T10:00:00Z",
                   "startState": {"workspaceNeverUsed": True, "hostCacheEmpty": True, "sessionCacheEmpty": True},
                   "observed": config(), "elapsedSeconds": 120.5, "resultSha256": HEX, "outcome": "pass",
                   "infraSubclass": NA}, overrides)


def infra_attempt(number: int, subclass: str = "provider") -> dict:
    return attempt(attempt=number, runId=f"run-000{number}", nonce=str(number) * 32, observed=None,
                   elapsedSeconds=None, resultSha256=None, outcome="infra-error", infraSubclass=subclass,
                   startState={"workspaceNeverUsed": False, "hostCacheEmpty": True, "sessionCacheEmpty": True})


def trial(**overrides) -> dict:
    return merged({"format": "braid-harness-trial-record/v0.1", "jobId": "job-1", "trialId": "trial-1",
                   "taskRef": {"taskId": "har-t001"}, "classificationRuleSha256": HEX, "requested": config(),
                   "attempts": [attempt()], "outcome": "pass", "infraSubclass": NA,
                   "executionAuthorization": False}, overrides)


def at(record: dict, pointer: str, value=None, *, delete: bool = False) -> dict:
    """A copy of record with the value at a JSON Pointer replaced or deleted."""
    result = copy.deepcopy(record)
    parts = pointer.lstrip("/").split("/")
    target = result
    for part in parts[:-1]:
        target = target[int(part)] if isinstance(target, list) else target[part]
    last = int(parts[-1]) if isinstance(target, list) else parts[-1]
    if delete:
        del target[last]
    else:
        target[last] = value
    return result


POSITIVES = {
    TASK: lambda: [task(), synthetic_task(), task(partition="private-holdout", qaStatus="qa-passed"),
                   task(oracle={"failToPass": ["t::a[1]"], "passToPass": []})],
    MANIFEST: lambda: [manifest(), manifest(status="frozen", lineages=[], edges=[], tasks=[],
                                            spec049={"l3Status": "joins-L1", "l4Qualifies": True})],
    QA: lambda: [qa(), pending_qa(), qa(review={"blind": [report("codex", HEX2)], "critiques": [],
                                                "adjudications": []}, qaStatus="qa-incomplete")],
    TRIAL: lambda: [
        trial(),
        trial(attempts=[infra_attempt(1), attempt(attempt=2, runId="run-0002", nonce="2" * 32,
                                                  outcome="fail")], outcome="fail"),
        trial(attempts=[infra_attempt(1), infra_attempt(2), infra_attempt(3, "setup")], outcome="infra-error",
              infraSubclass="setup"),
        trial(attempts=[], outcome="not-attempted", taskRef={"privateCommitment": HEX}),
        trial(requested=config(imageDigest=NA), attempts=[attempt(observed=config(imageDigest=NA))]),
    ],
}


def long_list(item, count: int, unique) -> list:
    return [unique(item, i) for i in range(count)]


# Broken records the generated probes cannot produce: cross-field rules and list bounds.
NAMED_NEGATIVES = {
    TASK: lambda: [
        at(synthetic_task(), "/provenance/prNumber", 99),
        at(task(), "/provenance/preFixCommit", NA),
        at(task(), "/provenance/spec049LineageId", "L1"),
        at(synthetic_task(), "/provenance/spec049LineageId", NA),
        at(task(), "/oracle/failToPass", [f"t{i}" for i in range(257)]),
        at(task(), "/files", [{"path": f"f{i}", "sha256": HEX} for i in range(513)]),
        at(synthetic_task(), "/provenance/spec049CaseIds", [f"L1-C{i:02d}-a" for i in range(17)]),
        task(origin="synthetic"),
        [],
    ],
    MANIFEST: lambda: [
        at(manifest(), "/lineages", [manifest()["lineages"][0]] * 257),
        at(manifest(), "/tasks", [manifest()["tasks"][0]] * 257),
        at(manifest(), "/edges", [manifest()["edges"][0]] * 4097),
        at(manifest(), "/lineages/0/taskIds", [f"t{i}" for i in range(257)]),
        at(manifest(), "/lineages/0/spec049Lineages", ["L1", "L1"]),
        at(manifest(), "/lineages/0/taskIds", ["t1", "t1"]),
        at(manifest(), "/privateHoldout/commitments", [HEX] * 4097),
        at(manifest(), "/assignment/seed", 2 ** 64),
        at(manifest(), "/tasks/0/recordPath", "a" * 300 + ".json"),
        [],
    ],
    QA: lambda: [
        at(qa(), "/review/blind", [report("claude", HEX), report("claude", HEX2)]),
        at(qa(), "/review/blind", [report("codex", HEX), report("codex", HEX2)]),
        at(qa(), "/review/blind", [report("claude", HEX), report("codex", HEX2), report("codex", HEX3)]),
        at(qa(), "/review/critiques", [qa()["review"]["critiques"][0]] * 2),
        at(qa(), "/review/critiques", [qa()["review"]["critiques"][1]] * 2),
        at(qa(), "/review/critiques", qa()["review"]["critiques"] + [qa()["review"]["critiques"][0]]),
        at(qa(), "/review/blind/0/citesReportSha256", HEX2),
        at(qa(), "/review/critiques/0/citesReportSha256", delete=True),
        at(qa(), "/probes", qa()["probes"] + [qa()["probes"][0]]),
        at(qa(), "/probes", [qa()["probes"][0]] * 2),
        at(qa(), "/probes", [qa()["probes"][1]] * 2),
        at(qa(), "/probes", [qa()["probes"][2]] * 2),
        at(qa(), "/probes", [qa()["probes"][3]] * 2),
        at(qa(), "/probes", [qa()["probes"][4]] * 2),
        at(qa(), "/oracle/runs", qa()["oracle"]["runs"] * 2),
        at(qa(), "/exploitAgent", {"result": "not-run", "venue": "spec-084", "recordSha256": NA}),
        at(qa(), "/exploitAgent", {"result": "not-run", "venue": NA, "recordSha256": HEX}),
        at(qa(), "/exploitAgent", {"result": "exploit-passed", "venue": NA, "recordSha256": HEX}),
        at(qa(), "/exploitAgent", {"result": "exploit-passed", "venue": "spec-084", "recordSha256": NA}),
        at(qa(), "/review/adjudications", qa()["review"]["adjudications"] * 65),
        [],
    ],
    TRIAL: lambda: [
        trial(outcome="infra-error"),
        trial(infraSubclass="provider"),
        trial(attempts=[attempt(infraSubclass="provider")]),
        trial(attempts=[infra_attempt(1)], outcome="infra-error"),
        trial(outcome="not-attempted"),
        trial(attempts=[], outcome="pass"),
        trial(attempts=[infra_attempt(1), infra_attempt(2), infra_attempt(3), attempt()]),
        trial(attempts=[attempt(startState={"workspaceNeverUsed": False, "hostCacheEmpty": True,
                                            "sessionCacheEmpty": True})]),
        trial(attempts=[attempt(startState={"workspaceNeverUsed": True, "hostCacheEmpty": False,
                                            "sessionCacheEmpty": True})]),
        trial(attempts=[attempt(startState={"workspaceNeverUsed": True, "hostCacheEmpty": True,
                                            "sessionCacheEmpty": False})]),
        trial(taskRef={"taskId": "har-t001", "privateCommitment": HEX}),
        *(trial(attempts=[attempt(**{key: None})]) for key in ("observed", "elapsedSeconds", "resultSha256")),
        [],
    ],
}

def vocabulary(schemas: list[dict]) -> list:
    """Every enum and const value in the schemas, to try as a replacement value."""
    found = []

    def walk(node):
        if isinstance(node, dict):
            for value in node.get("enum", []):
                found.append(value)
            if "const" in node and not isinstance(node["const"], (list, dict)):
                found.append(node["const"])
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)
    for schema in schemas:
        walk(schema)
    return sorted({json.dumps(v) for v in found})


SCALARS = ["", "~", "x" * 3000, "A" * 64, "a" * 63, "sha256:" + "a" * 63, "../x", "a b", "2026-13-01",
           "2026-11-30T25:00:00Z", -1, 0, 1.5, 10 ** 20, 86401, 257, 101, 4097, True, None, [], {}]


def probes(record, words: list) -> list:
    """Records derived from record by one edit each: delete a key, add a key, replace a value."""
    out = []

    def walk(node, path):
        if isinstance(node, dict):
            out.append(at(record, path + "/zzz", 1) if path else {**record, "zzz": 1})
            for key, value in node.items():
                out.append(at(record, f"{path}/{key}", delete=True))
                walk(value, f"{path}/{key}")
        elif isinstance(node, list):
            if node:
                out.append(at(record, path, node + node[:1]))
                out.append(at(record, path, []))
            for index, value in enumerate(node):
                walk(value, f"{path}/{index}")
        if path:
            replacements = SCALARS + words if isinstance(node, str) else SCALARS
            for value in replacements:
                if value != node:
                    out.append(at(record, path, value))
    walk(record, "")
    return out


PATTERN_NEEDS_A_CHARACTER = "the pattern already needs at least one character"
IF_REQUIRED = ("the field is also required by the record; this copy keeps the condition from holding "
               "vacuously if that requirement is ever dropped")
MATCHES_EVERY_VALUE = ("an item that is not an object, or lacks the key, matches every per-value contains, so "
                       "maxContains already refuses it")
EQUIVALENT = {
    TASK: {"drop required origin at /if": IF_REQUIRED,
           "del /$defs/relativePath/minLength": PATTERN_NEEDS_A_CHARACTER,
           "del /$defs/testIds/items/minLength": PATTERN_NEEDS_A_CHARACTER},
    MANIFEST: {"del /properties/tasks/items/properties/recordPath/minLength": PATTERN_NEEDS_A_CHARACTER,
               "del /properties/lineages/items/properties/spec049Lineages/maxItems":
                   "uniqueItems over a four-value enum already allows at most four"},
    QA: {"drop required result at /properties/exploitAgent/if": IF_REQUIRED,
         "del /$defs/modelReport/type": MATCHES_EVERY_VALUE,
         "del /properties/probes/oneOf/1/items/type": MATCHES_EVERY_VALUE,
         "drop required probe at /properties/probes/oneOf/1/items": MATCHES_EVERY_VALUE},
    TRIAL: {"del /$defs/label/minLength": PATTERN_NEEDS_A_CHARACTER,
            "drop required outcome at /allOf/1/if": IF_REQUIRED,
            "drop required outcome at /$defs/subclassMatchesOutcome/if": IF_REQUIRED,
            "drop required outcome at /$defs/attempt/allOf/1/if": IF_REQUIRED},
}


# Guard inventory: removing a guard from a schema file changes its count, so the change
# must be made here on purpose (generated probes alone would silently follow the schema).
GUARD_COUNTS = {TASK: 134, MANIFEST: 144, QA: 154, TRIAL: 145}


def guards(schema: dict):
    """(label, pointers an error must pass through to be affected, mutated schema) per guard removal."""
    keys = ("additionalProperties", "enum", "const", "pattern", "minItems", "maxItems", "minimum", "maximum",
            "minLength", "maxLength", "uniqueItems", "type", "not", "then", "else", "if", "$ref", "allOf",
            "contains", "maxContains", "required")

    def walk(node, pointer):
        if isinstance(node, dict):
            yield pointer, node
            for key, value in node.items():
                if key not in ("description", "required", "enum", "const"):
                    yield from walk(value, f"{pointer}/{key}")
        elif isinstance(node, list):
            for index, value in enumerate(node):
                yield from walk(value, f"{pointer}/{index}")

    for pointer, node in list(walk(schema, "")):
        for key in keys:
            if key not in node or (key == "additionalProperties" and node[key] is not False):
                continue
            if key == "required":
                for name in node["required"]:
                    mutant = copy.deepcopy(schema)
                    target = _get(mutant, pointer)
                    target["required"] = [r for r in target["required"] if r != name]
                    yield f"drop required {name} at {pointer or '/'}", {f"{pointer}/required"}, mutant
                continue
            mutant = copy.deepcopy(schema)
            del _get(mutant, pointer)[key]
            through = {f"{pointer}/then", f"{pointer}/else"} if key == "if" else {f"{pointer}/{key}"}
            yield f"del {pointer}/{key}", through, mutant
        for index in range(len(node.get("oneOf", []))):
            mutant = copy.deepcopy(schema)
            _get(mutant, pointer)["oneOf"][index] = {}
            yield f"loosen {pointer}/oneOf/{index}", {f"{pointer}/oneOf"}, mutant


def _get(document, pointer):
    for part in [p for p in pointer.split("/") if p]:
        document = document[int(part)] if isinstance(document, list) else document[part]
    return document


def traversed(schema: dict, error) -> set[str]:
    """Concrete schema pointers an error's keyword path passes through, $ref sites included."""
    node, pointer, seen = schema, "", set()
    for sub in error.context:
        seen |= traversed(schema, sub)
    tokens = list(error.absolute_schema_path)
    for token in tokens:
        while isinstance(node, dict) and token not in node and "$ref" in node:
            seen.add(pointer + "/$ref")
            pointer = node["$ref"][1:]
            node = _get(schema, pointer)
        pointer = f"{pointer}/{token}"
        seen.add(pointer)
        node = node[token] if isinstance(node, (dict, list)) else None
    parent = pointer.rsplit("/", 1)[0]
    seen.add(f"{parent}/{error.validator}")
    return seen


class SchemaCase:
    """Shared checks; each subclass names one schema and its format."""

    NAME = ""
    FORMAT = ""

    @classmethod
    def setUpClass(cls):
        try:
            import jsonschema
        except ImportError:  # pragma: no cover - development dependency
            raise unittest.SkipTest("jsonschema is a development dependency")
        cls.Validator = jsonschema.Draft202012Validator
        cls.schema = load(cls.NAME)
        cls.Validator.check_schema(cls.schema)
        cls.validator = cls.Validator(cls.schema)
        cls.positives = POSITIVES[cls.NAME]()
        words = [json.loads(v) for v in vocabulary([load(n) for n in (TASK, MANIFEST, QA, TRIAL)])]
        generated = [p for record in cls.positives for p in probes(record, words)]
        unique = {json.dumps(n, sort_keys=True): n for n in NAMED_NEGATIVES[cls.NAME]() + generated}
        cls.negatives = []
        for record in unique.values():
            errors = list(cls.validator.iter_errors(record))
            if errors:
                cls.negatives.append((record, [traversed(cls.schema, e) for e in errors]))

    def assertValid(self, value):
        self.assertEqual([e.message for e in self.validator.iter_errors(value)], [])

    def assertInvalid(self, value):
        self.assertFalse(self.validator.is_valid(value), value)

    def test_identity(self):
        self.assertEqual(self.schema["$schema"], "https://json-schema.org/draft/2020-12/schema")
        self.assertTrue(self.schema["$id"].endswith("/schemas/0.3.0-experimental/" + self.NAME))
        self.assertIs(self.schema["additionalProperties"], False)
        self.assertEqual(set(self.schema["required"]), set(self.schema["properties"]))
        self.assertEqual(self.schema["properties"]["format"], {"const": self.FORMAT})
        self.assertEqual(self.schema["properties"]["executionAuthorization"], {"const": False})

    def test_complete_records_validate(self):
        for record in self.positives:
            self.assertValid(record)

    def test_named_broken_records_refuse(self):
        for record in NAMED_NEGATIVES[self.NAME]():
            self.assertInvalid(record)

    def test_record_authorizes_nothing(self):
        for record in self.positives:
            self.assertInvalid({**record, "executionAuthorization": True})

    def test_guard_inventory_is_pinned(self):
        self.assertEqual(sum(1 for _ in guards(self.schema)), GUARD_COUNTS[self.NAME])

    def test_every_guard_is_needed(self):
        """procedure_002 negative control: removing any guard is noticed, except the listed equivalents."""
        survivors = []
        for label, through, mutant in guards(self.schema):
            validator = self.Validator(mutant)
            # Removing a guard can only revive a record whose every error passes through it.
            candidates = (r for r, paths in self.negatives if all(through & p for p in paths))
            if all(validator.is_valid(p) for p in self.positives) and \
                    not any(validator.is_valid(r) for r in candidates):
                survivors.append(label)
        self.assertEqual(sorted(survivors), sorted(EQUIVALENT[self.NAME]))


class TaskSchemaTests(SchemaCase, unittest.TestCase):
    NAME, FORMAT = TASK, "braid-harness-task/v0.1"

    def test_closed_vocabularies(self):
        props = self.schema["properties"]
        self.assertEqual(props["origin"]["enum"], ["repository-history", "synthetic"])
        self.assertEqual(props["stratum"]["enum"], ["continuity", "coordination", "repair"])
        self.assertEqual(props["qaStatus"]["enum"], QA_STATUS)
        self.assertEqual(self.schema["$defs"]["partition"]["enum"], PARTITIONS)

    def test_sc002_origin_and_provenance(self):
        self.assertInvalid(task(origin="native-session"))
        self.assertInvalid(task(verdict="pass"))
        for key in task()["provenance"]:
            with self.subTest(key=key):
                self.assertInvalid(at(task(), "/provenance/" + key, delete=True))
                # A synthetic record with any PR field, or a history record with not-applicable PR fields.
                history_value = task()["provenance"][key]
                synthetic_value = synthetic_task()["provenance"][key]
                self.assertInvalid(at(synthetic_task(), "/provenance/" + key, history_value))
                self.assertInvalid(at(task(), "/provenance/" + key, synthetic_value))


class ManifestSchemaTests(SchemaCase, unittest.TestCase):
    NAME, FORMAT = MANIFEST, "braid-harness-corpus-manifest/v0.1"

    def test_private_tasks_are_not_listed_by_partition(self):
        self.assertEqual(self.schema["$defs"]["publicPartition"]["enum"], ["discovery", "holdout", "unassigned"])
        self.assertInvalid(at(manifest(), "/tasks/0/partition", "private-holdout"))
        self.assertInvalid(at(manifest(), "/lineages/0/partition", "private-holdout"))
        for key in ("taskIds", "statements", "plainSha256", "salt"):
            self.assertInvalid(at(manifest(), "/privateHoldout/" + key, [HEX]))

    def test_repeated_commitments_are_allowed(self):
        # Identical private files give identical salted commitments.
        self.assertValid(at(manifest(), "/privateHoldout/commitments", [HEX, HEX]))


class QaSchemaTests(SchemaCase, unittest.TestCase):
    NAME, FORMAT = QA, "braid-harness-task-qa/v0.1"

    def test_closed_vocabularies(self):
        self.assertEqual(self.schema["properties"]["qaStatus"]["enum"], QA_STATUS)
        probe = self.schema["properties"]["probes"]["oneOf"][1]["items"]["properties"]["probe"]
        self.assertEqual(probe["enum"], PROBES)

    def test_one_review_per_reviewer_and_labels(self):
        self.assertInvalid(at(qa(), "/review/blind/1/reviewer", "claude"))
        self.assertInvalid(at(qa(), "/review/critiques/1/reviewer", "claude"))
        self.assertInvalid(at(qa(), "/review/blind/0/label", "human"))
        self.assertInvalid(at(qa(), "/review/adjudications/0/label", "model"))


class TrialSchemaTests(SchemaCase, unittest.TestCase):
    NAME, FORMAT = TRIAL, "braid-harness-trial-record/v0.1"

    def test_closed_vocabularies(self):
        self.assertEqual(self.schema["$defs"]["outcome"]["enum"], ["pass", "fail", "infra-error", "not-attempted"])
        self.assertEqual(self.schema["$defs"]["infraSubclassOrNotApplicable"]["enum"], INFRA + [NA])

    def test_infra_error_is_never_scored(self):
        for subclass in INFRA:
            self.assertValid(trial(attempts=[infra_attempt(1, subclass)], outcome="infra-error",
                                   infraSubclass=subclass))
            self.assertInvalid(trial(attempts=[attempt(infraSubclass=subclass)]))
            self.assertInvalid(trial(infraSubclass=subclass))

    def test_byte_identical_results_are_schema_valid(self):
        # REQ-011: reuse is detected by provenance (T014), not by equal bytes.
        second = trial(trialId="trial-2", attempts=[attempt(runId="run-0009", workspaceId="ws-0009", nonce="9" * 32)])
        self.assertEqual(trial()["attempts"][0]["resultSha256"], second["attempts"][0]["resultSha256"])
        self.assertValid(second)

    def test_drift_and_overtime_are_left_to_the_validator(self):
        # procedure_010: the schema records both; T014 classifies drift as config-drift and overtime as fail.
        self.assertValid(trial(attempts=[attempt(observed=config(modelId="other-model"))]))
        self.assertValid(trial(attempts=[attempt(elapsedSeconds=901.0)]))


class SharedDefinitionTests(unittest.TestCase):
    """The schemas are self-contained, so the copies of shared definitions must agree."""

    def test_refs_are_local(self):
        def refs(node):
            if isinstance(node, dict):
                if "$ref" in node:
                    yield node["$ref"]
                for value in node.values():
                    yield from refs(value)
            elif isinstance(node, list):
                for value in node:
                    yield from refs(value)
        for name in (TASK, MANIFEST, QA, TRIAL):
            for ref in refs(load(name)):
                self.assertTrue(ref.startswith("#/$defs/"), (name, ref))
            self.assertNotIn("braid-harness-unit-verdict", (SCHEMAS / name).read_text())

    def test_copies_agree(self):
        task_s, manifest_s, qa_s, trial_s = (load(n) for n in (TASK, MANIFEST, QA, TRIAL))
        for name in ("id", "sha256"):
            self.assertEqual(task_s["$defs"][name], manifest_s["$defs"][name])
            self.assertEqual(task_s["$defs"][name], qa_s["$defs"][name])
            self.assertEqual(task_s["$defs"][name], trial_s["$defs"][name])
        self.assertEqual(manifest_s["$defs"]["timestamp"], qa_s["$defs"]["timestamp"])
        self.assertEqual(manifest_s["$defs"]["timestamp"], trial_s["$defs"]["timestamp"])
        self.assertEqual(task_s["properties"]["qaStatus"], manifest_s["$defs"]["qaStatus"])
        self.assertEqual(task_s["properties"]["qaStatus"], qa_s["properties"]["qaStatus"])
        self.assertEqual(task_s["properties"]["stratum"], manifest_s["$defs"]["stratum"])
        self.assertEqual(task_s["$defs"]["commit"]["pattern"], qa_s["properties"]["corpusCommit"]["pattern"])
        budget, configuration = task_s["properties"]["resourceBudget"]["properties"], \
            trial_s["$defs"]["configuration"]["properties"]
        for key in ("timeoutSeconds", "cpus", "memoryMiB", "diskMiB"):
            self.assertEqual(budget[key], configuration[key])
        self.assertEqual(task_s["$defs"]["syntheticProvenance"]["properties"]["spec049LineageId"]["enum"],
                         manifest_s["properties"]["lineages"]["items"]["properties"]["spec049Lineages"]["items"]["enum"])


if __name__ == "__main__":
    unittest.main()
