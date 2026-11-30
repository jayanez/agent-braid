# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-082 T004 (REQ-002 / SC-002, REQ-004 / SC-004, REQ-005 / SC-005): the corpus validator.

A consistent synthetic corpus, with a private store, validates; each broken variant
refuses with its reason code and JSON Pointer. The stdlib schema interpreter accepts
exactly what jsonschema accepts on every T003 record and probe. The mutation control
(``tests/harness_guard_mutants.py``) removes each guard of the module in turn, and
negates each condition, and requires some case to notice every mutant.
"""
from __future__ import annotations

import copy
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import harness_guard_mutants  # noqa: E402
import test_harness_task_schemas as S  # noqa: E402  (fixtures and probes only)

from agent_braid import harness_task_corpus as corpus  # noqa: E402

SALT = b"s" * 32
LATER = "2026-12-01T10:00:00Z"
EARLIER = "2026-11-29T10:00:00Z"
ROSTER = b"SPEC-049 case roster\n"
SOURCES = {"specs/049/case-roster.md": ROSTER}
GUARD_SITES = 109  # pinned: a new or removed guard must change this on purpose


# --- fixture builders --------------------------------------------------------------------


def files_for(task_id: str) -> dict[str, bytes]:
    return {"statement.md": f"Statement of {task_id}.\n".encode(), "solution/fix.patch": f"fix {task_id}\n".encode()}


def record_for(task_id, lineage, partition, *, spec049=None, stratum="repair"):
    """A task record whose files are files_for(task_id); synthetic when spec049 names a lineage."""
    listed = [{"path": p, "sha256": corpus.file_sha256(b)} for p, b in files_for(task_id).items()]
    fields = dict(taskId=task_id, lineage=lineage, partition=partition, stratum=stratum, files=listed,
                  statement=dict(listed[0]), referenceSolutionSha256=listed[1]["sha256"],
                  canaryId=f"canary-{task_id.lower()}")
    if spec049 is None:
        return S.task(**fields)
    record = S.synthetic_task(**fields)
    record["provenance"].update(spec049LineageId=spec049, spec049CaseIds=[f"{spec049}-C01-a"],
                                spec049Record={"path": "specs/049/case-roster.md",
                                               "sha256": corpus.file_sha256(ROSTER)})
    return record


PUBLIC = [("har-t001", "lin-01", "discovery", {}), ("har-t002", "lin-01", "discovery", {}),
          ("har-t003", "lin-02", "holdout", {}),
          ("L1-C03-a", "L1", "holdout", {"spec049": "L1", "stratum": "coordination"}),
          ("L3-C02-a", "L3", "unassigned", {"spec049": "L3", "stratum": "coordination"})]
PRIVATE = [record_for("har-p001", "lin-p1", "private-holdout"), record_for("har-p002", "lin-p1", "private-holdout")]


def corpus_fixture():
    """(manifest, {recordPath: bytes}) for one consistent corpus."""
    records, entries = {}, []
    for task_id, lineage, partition, extra in PUBLIC:
        record = record_for(task_id, lineage, partition, **extra)
        data = json.dumps(record, sort_keys=True).encode()
        path = f"tasks/{task_id}/task.json"
        records[path] = data
        entries.append({"taskId": task_id, "lineage": lineage, "stratum": record["stratum"], "partition": partition,
                        "qaStatus": "pending", "recordPath": path, "recordSha256": corpus.file_sha256(data)})
    manifest = S.manifest(
        tasks=entries,
        lineages=[{"lineageId": "lin-01", "partition": "discovery", "spec049Lineages": [],
                   "taskIds": ["har-t001", "har-t002"]},
                  {"lineageId": "lin-02", "partition": "holdout", "spec049Lineages": [], "taskIds": ["har-t003"]},
                  {"lineageId": "L1", "partition": "holdout", "spec049Lineages": ["L1"], "taskIds": ["L1-C03-a"]},
                  {"lineageId": "L3", "partition": "unassigned", "spec049Lineages": ["L3"],
                   "taskIds": ["L3-C02-a"]}],
        edges=[{"from": "har-t001", "to": "har-t002", "relation": "shared-fixture", "evidence": "same test module"}],
        privateHoldout={"commitments": sorted(corpus.commitment(SALT, b) for r in PRIVATE
                                              for b in files_for(r["taskId"]).values()),
                        "lineageCount": 1, "countsByStratum": {"continuity": 0, "coordination": 0, "repair": 2},
                        "countsByQaStatus": {"pending": 2, "qa-incomplete": 0, "qa-passed": 0, "rejected": 0,
                                             "withdrawn": 0}, "useCount": 0})
    return manifest, records


def private_store():
    return [(record, files_for(record["taskId"])) for record in PRIVATE]


def repartition(manifest, lineage_index, partition):
    """Move one lineage and its tasks to another partition."""
    result = copy.deepcopy(manifest)
    lineage = result["lineages"][lineage_index]
    lineage["partition"] = partition
    for task in result["tasks"]:
        if task["taskId"] in lineage["taskIds"]:
            task["partition"] = partition
    return result


def merged_l3(manifest):
    """L3 joined into the L1 lineage by a recorded edge."""
    result = copy.deepcopy(manifest)
    result["lineages"] = result["lineages"][:2] + [
        {"lineageId": "L1", "partition": "holdout", "spec049Lineages": ["L1", "L3"],
         "taskIds": ["L1-C03-a", "L3-C02-a"]}]
    result["tasks"][4].update(lineage="L1", partition="holdout")
    result["edges"].append({"from": "L1-C03-a", "to": "L3-C02-a", "relation": "shared-fixture",
                            "evidence": "same GitRuntimeTests.setUp base"})
    return result


def without_l3(manifest):
    result = copy.deepcopy(manifest)
    result["tasks"].pop(4)
    result["lineages"].pop(3)
    return result


def with_l4(manifest, partition="holdout"):
    result = copy.deepcopy(manifest)
    result["tasks"].append({"taskId": "L4-C04-a", "lineage": "L4", "stratum": "continuity", "partition": partition,
                            "qaStatus": "pending", "recordPath": "tasks/L4-C04-a/task.json", "recordSha256": S.HEX})
    result["lineages"].append({"lineageId": "L4", "partition": partition, "spec049Lineages": ["L4"],
                               "taskIds": ["L4-C04-a"]})
    return result


def with_record(manifest, records, index, record_or_bytes):
    """(manifest, records) with task ``index``'s record replaced and its hash updated."""
    data = record_or_bytes if isinstance(record_or_bytes, bytes) else \
        json.dumps(record_or_bytes, sort_keys=True).encode()
    path = manifest["tasks"][index]["recordPath"]
    return S.at(manifest, f"/tasks/{index}/recordSha256", corpus.file_sha256(data)), {**records, path: data}


# --- cases -------------------------------------------------------------------------------


def cases():
    """(label, expected, pointer, call(module)); expected is None (the call passes), a
    refusal code, or ("returns", value)."""
    manifest, records = corpus_fixture()
    record = record_for("har-t001", "lin-01", "discovery")
    files = files_for("har-t001")
    synthetic = record_for("L1-C03-a", "L1", "holdout", spec049="L1", stratum="coordination")
    stored = json.loads(records["tasks/har-t001/task.json"])
    stored_l1 = json.loads(records["tasks/L1-C03-a/task.json"])
    private = {"p.md": b"x" * 50 + b"\nshort\n" + b"y" * 45 + b"\n" + b"z" * 39 + b"\n"}
    baseline = [b"public line\n  " + b"y" * 45 + b" more public text\n"]
    out = []

    def add(label, expected, pointer, call):
        out.append((label, expected, pointer, call))

    def markers(m):
        return m.private_markers(["har-p001"], private, baseline)

    # Complete inputs pass.
    add("task", None, None, lambda m: m.validate_task(record, files))
    add("synthetic", None, None, lambda m: m.validate_task(synthetic, files_for("L1-C03-a"), SOURCES))
    add("manifest", None, None, lambda m: m.validate_manifest(manifest, records, LATER, manifest, SOURCES))
    add("manifest without records", None, None, lambda m: m.validate_manifest(manifest))
    add("outcome, no previous manifest", None, None, lambda m: m.validate_manifest(manifest, None, LATER))
    add("manifest without L3", None, None, lambda m: m.validate_manifest(without_l3(manifest)))
    add("qa", None, None, lambda m: m.check_schema(S.qa(), m.QA_SCHEMA))
    add("trial record (number and type list)", None, None,
        lambda m: m.check_schema(S.trial(attempts=[S.attempt(elapsedSeconds=1.5)]), "harness-trial-record.schema.json"))
    add("number refuses text", "schema-type", "", lambda m: m.check("1", {"type": "number"}, {}))
    add("type list refuses other types", "schema-type", "", lambda m: m.check(1, {"type": ["string", "null"]}, {}))
    add("private store", None, None, lambda m: m.check_private_store(manifest, SALT, private_store(), SOURCES))
    add("use count", None, None, lambda m: m.check_use_count(manifest, 0))
    add("clean public tree", None, None,
        lambda m: m.check_public([("README.md", b"short and " + b"y" * 45 + b" z" * 39)], markers(m)))
    add("integer-valued float", None, None, lambda m: m.validate_task(S.at(record, "/resourceBudget/cpus", 2.0)))
    add("lineage count equal to tasks", None, None,
        lambda m: m.validate_manifest(S.at(manifest, "/privateHoldout/lineageCount", 2)))
    add("L4 in discovery unqualified", None, None, lambda m: m.validate_manifest(with_l4(manifest, "discovery")))
    add("salt of 16 bytes", ("returns", corpus.file_sha256(b"k" * 16 + b"x")), None,
        lambda m: m.commitment(b"k" * 16, b"x"))

    # Schema interpreter (SC-002 shape, with a reason code and pointer).
    add("unknown key", "schema-unknown-key", "/verdict", lambda m: m.validate_task({**record, "verdict": "pass"}))
    add("missing key", "schema-required", "/canaryId",
        lambda m: m.validate_task(S.at(record, "/canaryId", delete=True)))
    add("wrong type", "schema-type", "/resourceBudget/cpus",
        lambda m: m.validate_task(S.at(record, "/resourceBudget/cpus", "2")))
    add("bool is not integer", "schema-type", "/resourceBudget/cpus",
        lambda m: m.validate_task(S.at(record, "/resourceBudget/cpus", True)))
    add("fraction is not integer", "schema-type", "/resourceBudget/cpus",
        lambda m: m.validate_task(S.at(record, "/resourceBudget/cpus", 2.5)))
    add("const", "schema-const", "/format", lambda m: m.validate_task({**record, "format": "x"}))
    add("authorization is not an integer", "schema-const", "/executionAuthorization",
        lambda m: m.validate_task({**record, "executionAuthorization": 0}))
    add("closed origin", "schema-enum", "/origin", lambda m: m.validate_task({**record, "origin": "native-session"}))
    add("min items", "schema-min-items", "/oracle/failToPass",
        lambda m: m.validate_task(S.at(record, "/oracle/failToPass", [])))
    add("max items", "schema-max-items", "/oracle/failToPass",
        lambda m: m.validate_task(S.at(record, "/oracle/failToPass", [f"t{i}" for i in range(257)])))
    add("unique items", "schema-unique-items", "/oracle/failToPass",
        lambda m: m.validate_task(S.at(record, "/oracle/failToPass", ["t", "t"])))
    add("min length", "schema-min-length", "/rightsBasis", lambda m: m.validate_task({**record, "rightsBasis": ""}))
    add("max length", "schema-max-length", "/rightsBasis",
        lambda m: m.validate_task({**record, "rightsBasis": "x" * 257}))
    add("max length boundary", None, None, lambda m: m.validate_task({**record, "rightsBasis": "x" * 256}))
    add("pattern", "schema-pattern", "/taskId", lambda m: m.validate_task({**record, "taskId": "../x"}))
    add("trailing newline", "schema-pattern", "/taskId", lambda m: m.validate_task({**record, "taskId": "har-t001\n"}))
    add("range", "schema-range", "/resourceBudget/cpus",
        lambda m: m.validate_task(S.at(record, "/resourceBudget/cpus", 0)))
    add("range max", "schema-range", "/resourceBudget/cpus",
        lambda m: m.validate_task(S.at(record, "/resourceBudget/cpus", 257)))
    add("synthetic with PR field", "schema-const", "/provenance/prNumber",
        lambda m: m.validate_task(S.at(synthetic, "/provenance/prNumber", 7)))
    add("history with not-applicable", "schema-pattern", "/provenance/fixCommit",
        lambda m: m.validate_task(S.at(record, "/provenance/fixCommit", "not-applicable")))
    add("one-of", "schema-one-of", "/oracle", lambda m: m.check_schema(S.qa(oracle=[]), m.QA_SCHEMA))
    add("not", "schema-not", "/review/blind/0",
        lambda m: m.check_schema(S.at(S.qa(), "/review/blind/0/citesReportSha256", S.HEX), m.QA_SCHEMA))
    add("contains", "schema-contains", "/review/blind",
        lambda m: m.check_schema(S.at(S.qa(), "/review/blind/1/reviewer", "claude"), m.QA_SCHEMA))
    add("min contains", "schema-contains", "",
        lambda m: m.check([1], {"contains": {"const": 2}, "minContains": 1}, {}))
    add("bad ref", "schema-ref", "", lambda m: m.check(1, {"$ref": "#/other/x"}, {}))
    add("unsupported keyword", "schema-unsupported", "", lambda m: m.check(1, {"exclusiveMinimum": 0}, {}))
    add("schema-valued additionalProperties", "schema-unsupported", "",
        lambda m: m.check({}, {"additionalProperties": {"type": "string"}}, {}))
    add("missing schema", "schema-missing", "", lambda m: m.check_schema({}, "absent.schema.json"))

    # Task record rules.
    add("duplicate file", "duplicate-file", "/files/1/path",
        lambda m: m.validate_task(S.at(record, "/files/1", record["files"][0])))
    add("statement not listed", "statement-not-listed", "/statement",
        lambda m: m.validate_task(S.at(record, "/statement/sha256", S.HEX3)))
    add("solution not listed", "solution-not-listed", "/referenceSolutionSha256",
        lambda m: m.validate_task({**record, "referenceSolutionSha256": S.HEX3}))
    add("case of another lineage", "case-lineage-mismatch", "/provenance/spec049CaseIds/0",
        lambda m: m.validate_task(S.at(synthetic, "/provenance/spec049CaseIds", ["L2-C01-a"])))
    add("files differ", "files-mismatch", "/files", lambda m: m.validate_task(record, {**files, "extra": b""}))
    add("wrong hash", "hash-mismatch", "/files/0/sha256",
        lambda m: m.validate_task(record, {**files, "statement.md": b"changed"}))
    add("SPEC-049 record missing", "spec049-record-missing", "/provenance/spec049Record/path",
        lambda m: m.validate_task(synthetic, None, {}))
    add("SPEC-049 record changed", "spec049-record-hash", "/provenance/spec049Record/sha256",
        lambda m: m.validate_task(synthetic, None, {"specs/049/case-roster.md": b"edited roster\n"}))

    # Manifest: lineages and partitions (SC-004).
    add("duplicate task", "duplicate-task", "/tasks/1/taskId",
        lambda m: m.validate_manifest(S.at(manifest, "/tasks/1", manifest["tasks"][0])))
    add("proportions", "proportions-not-100", "/assignment/proportions",
        lambda m: m.validate_manifest(S.at(manifest, "/assignment/proportions/holdout", 41)))
    add("duplicate lineage", "duplicate-lineage", "/lineages/1/lineageId",
        lambda m: m.validate_manifest(S.at(manifest, "/lineages/1/lineageId", "lin-01")))
    add("lineage lists unknown task", "unknown-task", "/lineages/1/taskIds/0",
        lambda m: m.validate_manifest(S.at(manifest, "/lineages/1/taskIds/0", "har-p999")))
    add("task in two lineages", "task-in-two-lineages", "/lineages/1/taskIds/1",
        lambda m: m.validate_manifest(S.at(manifest, "/lineages/1/taskIds", ["har-t003", "har-t001"])))
    add("task without lineage", "task-without-lineage", "/tasks/2/taskId",
        lambda m: m.validate_manifest(S.at(manifest, "/lineages", [manifest["lineages"][i] for i in (0, 2, 3)])))
    add("lineage mismatch", "lineage-mismatch", "/tasks/2/lineage",
        lambda m: m.validate_manifest(S.at(manifest, "/tasks/2/lineage", "lin-01")))
    add("lineage spans two partitions", "lineage-crosses-partitions", "/tasks/1/partition",
        lambda m: m.validate_manifest(S.at(manifest, "/tasks/1/partition", "holdout")))
    add("edge from unknown task", "unknown-task", "/edges/0/from",
        lambda m: m.validate_manifest(S.at(manifest, "/edges/0/from", "har-p999")))
    add("edge to unknown task", "unknown-task", "/edges/0/to",
        lambda m: m.validate_manifest(S.at(manifest, "/edges/0/to", "har-p999")))
    add("lineage is not a component", "lineages-not-components", "/lineages",
        lambda m: m.validate_manifest(S.at(manifest, "/edges", manifest["edges"] + [
            {"from": "har-t002", "to": "har-t003", "relation": "unresolved", "evidence": "undecided"}])))
    add("split component", "lineages-not-components", "/lineages",
        lambda m: m.validate_manifest(S.at(manifest, "/edges", [])))

    # SPEC-049 D1.
    merged = merged_l3(manifest)
    alone = repartition(S.at(manifest, "/spec049/l3Status", "stands-alone"), 3, "discovery")
    add("L1 split", "spec049-lineage-split", "/lineages/2",
        lambda m: m.validate_manifest(S.at(manifest, "/lineages/1/spec049Lineages", ["L1"])))
    add("L3 assigned while unresolved", "l3-assigned-while-unresolved", "/lineages/3/partition",
        lambda m: m.validate_manifest(repartition(manifest, 3, "holdout")))
    add("L3 merged while unresolved", "l3-merged-while-unresolved", "/lineages/2",
        lambda m: m.validate_manifest(repartition(merged, 2, "unassigned")))
    add("resolved L3 joins L1", None, None,
        lambda m: m.validate_manifest(S.at(merged, "/spec049/l3Status", "joins-L1")))
    add("resolved L3 stands alone", None, None, lambda m: m.validate_manifest(alone))
    add("resolved L3 left unassigned", "unassigned-lineage", "/lineages/3/partition",
        lambda m: m.validate_manifest(S.at(manifest, "/spec049/l3Status", "stands-alone")))
    add("L3 not joined", "l3-not-joined", "/lineages/3",
        lambda m: m.validate_manifest(S.at(alone, "/spec049/l3Status", "joins-L1")))
    add("L3 not alone", "l3-not-alone", "/lineages/2",
        lambda m: m.validate_manifest(S.at(merged, "/spec049/l3Status", "stands-alone")))
    add("unassigned lineage without L3", "unassigned-lineage", "/lineages/1/partition",
        lambda m: m.validate_manifest(repartition(manifest, 1, "unassigned")))
    add("L4 held out when it qualifies", None, None,
        lambda m: m.validate_manifest(S.at(with_l4(manifest), "/spec049/l4Qualifies", True)))
    add("L4 held out unqualified", "l4-held-out-unqualified", "/lineages/4/partition",
        lambda m: m.validate_manifest(with_l4(manifest)))

    # Records behind the manifest.
    path0 = manifest["tasks"][0]["recordPath"]
    add("record missing", "record-missing", "/tasks/0/recordPath",
        lambda m: m.validate_manifest(manifest, {k: v for k, v in records.items() if k != path0}))
    add("record hash", "hash-mismatch", "/tasks/0/recordSha256",
        lambda m: m.validate_manifest(manifest, {**records, path0: json.dumps(stored, indent=1).encode()}))
    add("record not JSON", "record-not-json", "/tasks/0/recordPath",
        lambda m: m.validate_manifest(*with_record(manifest, records, 0, b"not json")))
    add("record invalid", "record-invalid", "/tasks/0/recordPath",
        lambda m: m.validate_manifest(*with_record(manifest, records, 0, {**stored, "verdict": 1})))
    for key, value in (("taskId", "har-t009"), ("lineage", "lin-02"), ("stratum", "continuity"),
                       ("partition", "holdout"), ("qaStatus", "qa-passed")):
        add(f"record disagrees on {key}", "record-disagrees", f"/tasks/0/{key}",
            lambda m, k=key, v=value: m.validate_manifest(*with_record(manifest, records, 0, {**stored, k: v})))
    add("record of a changed SPEC-049 source", "record-invalid", "/tasks/3/recordPath",
        lambda m: m.validate_manifest(manifest, records, None, None, {"specs/049/case-roster.md": b"edited\n"}))
    add("duplicate canary", "duplicate-canary", "/tasks/1/recordPath",
        lambda m: m.validate_manifest(*with_record(
            manifest, records, 1, {**json.loads(records["tasks/har-t002/task.json"]),
                                   "canaryId": stored["canaryId"]})))
    add("SPEC-049 lineage undeclared", "spec049-lineage-undeclared", "/tasks/3/lineage",
        lambda m: m.validate_manifest(S.at(manifest, "/lineages/2/spec049Lineages", []), records))
    add("SPEC-049 label unbacked", "spec049-label-unbacked", "/lineages/1/spec049Lineages",
        lambda m: m.validate_manifest(S.at(manifest, "/lineages/1/spec049Lineages", ["L2"]), records))
    relabelled = copy.deepcopy(stored_l1)
    relabelled["provenance"].update(spec049LineageId="L2", spec049CaseIds=["L2-C01-a"])
    add("SPEC-049 label of another lineage", "spec049-lineage-undeclared", "/tasks/3/lineage",
        lambda m: m.validate_manifest(*with_record(manifest, records, 3, relabelled)))

    # Partition before any outcome.
    moved = repartition(manifest, 1, "discovery")
    add("assigned after outcome", "assigned-after-outcome", "/assignment/assignedAt",
        lambda m: m.validate_manifest(manifest, None, EARLIER))
    add("assigned at outcome time", "assigned-after-outcome", "/assignment/assignedAt",
        lambda m: m.validate_manifest(manifest, None, manifest["assignment"]["assignedAt"]))
    add("outcome time malformed", "invalid-outcome-time", "", lambda m: m.validate_manifest(manifest, None, "9"))
    add("outcome time not text", "invalid-outcome-time", "", lambda m: m.validate_manifest(manifest, None, 9))
    add("partition changed after outcome", "partition-after-outcome", "/tasks/2/partition",
        lambda m: m.validate_manifest(moved, None, LATER, manifest))
    add("partition changed before any outcome", None, None, lambda m: m.validate_manifest(moved, None, None, manifest))
    add("assignment changed after outcome", "partition-after-outcome", "/assignment",
        lambda m: m.validate_manifest(S.at(manifest, "/assignment/seed", 7), None, LATER, manifest))
    add("task removed after outcome", "partition-after-outcome", "/tasks",
        lambda m: m.validate_manifest(without_l3(manifest), None, LATER, manifest))
    add("task added after outcome", "partition-after-outcome", "/tasks",
        lambda m: m.validate_manifest(manifest, None, LATER, without_l3(manifest)))
    grown = S.at(S.at(manifest, "/privateHoldout/countsByStratum/repair", 3),
                 "/privateHoldout/countsByQaStatus/pending", 3)
    grown["privateHoldout"]["commitments"] = manifest["privateHoldout"]["commitments"] + [S.HEX]
    add("private split changed after outcome", "partition-after-outcome", "/privateHoldout",
        lambda m: m.validate_manifest(grown, None, LATER, manifest))
    add("use count grows after outcome", None, None,
        lambda m: m.validate_manifest(S.at(manifest, "/privateHoldout/useCount", 3), None, LATER, manifest))

    # Private split (SC-005).
    add("private counts disagree", "private-counts-disagree", "/privateHoldout/countsByQaStatus",
        lambda m: m.validate_manifest(S.at(manifest, "/privateHoldout/countsByQaStatus/pending", 3)))
    add("private tasks without lineage", "private-lineage-count", "/privateHoldout/lineageCount",
        lambda m: m.validate_manifest(S.at(manifest, "/privateHoldout/lineageCount", 0)))
    add("more private lineages than tasks", "private-lineage-count", "/privateHoldout/lineageCount",
        lambda m: m.validate_manifest(S.at(manifest, "/privateHoldout/lineageCount", 3)))
    add("private tasks without commitments", "private-commitments", "/privateHoldout/commitments",
        lambda m: m.validate_manifest(S.at(manifest, "/privateHoldout/commitments", [])))
    add("fewer commitments than private tasks", "private-commitments", "/privateHoldout/commitments",
        lambda m: m.validate_manifest(S.at(manifest, "/privateHoldout/commitments", [S.HEX])))
    no_private = {"commitments": [S.HEX], "lineageCount": 0,
                  "countsByStratum": {"continuity": 0, "coordination": 0, "repair": 0},
                  "countsByQaStatus": {k: 0 for k in manifest["privateHoldout"]["countsByQaStatus"]}, "useCount": 0}
    add("commitments without private tasks", "private-commitments", "/privateHoldout/commitments",
        lambda m: m.validate_manifest({**manifest, "privateHoldout": no_private}))
    add("weak salt", "weak-salt", "", lambda m: m.commitment(b"k" * 15, b"x"))
    add("salt not bytes", "weak-salt", "", lambda m: m.commitment("s" * 32, b"x"))
    add("private record invalid", "private-task-invalid", "/privateHoldout/1",
        lambda m: m.check_private_store(manifest, SALT, [private_store()[0],
                                                         (private_store()[1][0], {"statement.md": b"x"})]))
    add("private record not private", "private-task-partition", "/privateHoldout/0",
        lambda m: m.check_private_store(manifest, SALT, [(record, files)] + private_store()[1:]))
    add("private stratum counts", "private-counts-mismatch", "/privateHoldout/countsByStratum",
        lambda m: m.check_private_store(
            S.at(S.at(manifest, "/privateHoldout/countsByStratum/repair", 1),
                 "/privateHoldout/countsByStratum/continuity", 1), SALT, private_store()))
    add("private status counts", "private-counts-mismatch", "/privateHoldout/countsByQaStatus",
        lambda m: m.check_private_store(
            S.at(S.at(manifest, "/privateHoldout/countsByQaStatus/pending", 1),
                 "/privateHoldout/countsByQaStatus/rejected", 1), SALT, private_store()))
    add("private lineage count", "private-counts-mismatch", "/privateHoldout/lineageCount",
        lambda m: m.check_private_store(S.at(manifest, "/privateHoldout/lineageCount", 2), SALT, private_store()))
    add("commitments mismatch", "commitments-mismatch", "/privateHoldout/commitments",
        lambda m: m.check_private_store(manifest, b"t" * 32, private_store()))
    add("plain hash is not a commitment", "commitments-mismatch", "/privateHoldout/commitments",
        lambda m: m.check_private_store(
            S.at(manifest, "/privateHoldout/commitments",
                 sorted(corpus.file_sha256(b) for r in PRIVATE for b in files_for(r["taskId"]).values())),
            SALT, private_store()))
    add("use count", "use-count-mismatch", "/privateHoldout/useCount", lambda m: m.check_use_count(manifest, 1))
    add("use count type", "use-count-mismatch", "/privateHoldout/useCount",
        lambda m: m.check_use_count(manifest, False))
    add("planted private line", "private-bytes-in-public", "",
        lambda m: m.check_public([("docs/a.md", b"prefix " + b"x" * 50 + b" suffix")], markers(m)))
    add("planted plain hash", "private-bytes-in-public", "",
        lambda m: m.check_public([("ctx", corpus.file_sha256(private["p.md"]).encode())], markers(m)))
    add("planted upper-case hash", "private-bytes-in-public", "",
        lambda m: m.check_public([("ctx", corpus.file_sha256(private["p.md"]).upper().encode())], markers(m)))
    add("planted private id", "private-bytes-in-public", "",
        lambda m: m.check_public([("history:abc", b"task har-p001 failed")], markers(m)))
    add("39-character private line is not scanned", None, None,
        lambda m: m.check_public([("docs/b.md", b"z" * 39)], markers(m)))
    add("40 characters, counted as text", "private-bytes-in-public", "",
        lambda m: m.check_public([("docs/c.md", "é".encode() * 40)],
                                 m.private_markers([], {"p": "é".encode() * 40}, [])))
    add("20 two-byte characters are not scanned", None, None,
        lambda m: m.check_public([("docs/d.md", "é".encode() * 20)],
                                 m.private_markers([], {"p": "é".encode() * 20}, [])))
    return out


def run_case(module, expected, pointer, call):
    """None when the case behaves as expected, otherwise a short failure text."""
    try:
        result = call(module)
    except module.CorpusError as error:
        if (error.code, error.pointer) == (expected, pointer):
            return None
        return f"refused {error.code} at {error.pointer}"
    except Exception as error:  # an unexpected exception fails the case, so the mutant is noticed
        return f"crashed with {type(error).__name__}"
    if isinstance(expected, tuple):
        return None if result == expected[1] else f"returned {result!r}"
    return None if expected is None else "accepted"


class CorpusValidatorTests(unittest.TestCase):
    def test_cases(self):
        for label, expected, pointer, call in cases():
            with self.subTest(label):
                self.assertIsNone(run_case(corpus, expected, pointer, call))

    def test_lineages_are_components(self):
        edges = [{"from": "a", "to": "b"}, {"from": "c", "to": "b"}, {"from": "d", "to": "e"}]
        self.assertEqual(corpus.components("abcdef", edges),
                         [frozenset("abc"), frozenset("de"), frozenset("f")])
        self.assertEqual(corpus.components("abcdef", reversed(edges)), corpus.components("abcdef", edges))

    def test_commitment_is_salted(self):
        self.assertEqual(corpus.commitment(SALT, b"data"), corpus.file_sha256(SALT + b"data"))
        self.assertNotEqual(corpus.commitment(SALT, b"data"), corpus.file_sha256(b"data"))

    def test_schema_keywords_are_supported(self):
        def keywords(node):
            if isinstance(node, dict):
                yield from node
                for key, value in node.items():
                    if key in ("properties", "$defs"):
                        for child in value.values():
                            yield from keywords(child)
                    elif key not in ("const", "enum", "required"):
                        yield from keywords(value)
            elif isinstance(node, list):
                for value in node:
                    yield from keywords(value)
        for name in (S.TASK, S.MANIFEST, S.QA, S.TRIAL):
            self.assertLessEqual(set(keywords(S.load(name))), corpus.KEYWORDS, name)


class InterpreterAgreementTests(unittest.TestCase):
    """The stdlib interpreter accepts exactly what jsonschema accepts on the T003 records and probes."""

    def test_agrees_with_jsonschema(self):
        try:
            import jsonschema
        except ImportError:  # pragma: no cover - development dependency
            self.skipTest("jsonschema is a development dependency")
        words = [json.loads(v) for v in S.vocabulary([S.load(n) for n in (S.TASK, S.MANIFEST, S.QA, S.TRIAL)])]
        for name in (S.TASK, S.MANIFEST, S.QA, S.TRIAL):
            schema = S.load(name)
            reference = jsonschema.Draft202012Validator(schema)
            records = S.POSITIVES[name]() + S.NAMED_NEGATIVES[name]()
            records += [p for r in S.POSITIVES[name]() for p in S.probes(r, words)]
            disagreements = [i for i, r in enumerate(records)
                             if corpus._matches(r, schema, schema, "") != reference.is_valid(r)]
            self.assertEqual(disagreements, [], name)


class MutationControlTests(unittest.TestCase):
    def test_every_guard_is_needed(self):
        """procedure_002/004/005 negative control: every guard mutant makes some case fail."""
        all_cases = cases()

        def noticed(module):
            return any(run_case(module, *case[1:]) is not None for case in all_cases)
        self.assertFalse(noticed(corpus))  # the unmutated module passes every case
        left, sites = harness_guard_mutants.survivors(corpus, noticed)
        self.assertEqual(left, [])
        self.assertEqual(sites, GUARD_SITES)


if __name__ == "__main__":
    unittest.main()
