# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-082 T004 (REQ-002 / SC-002, REQ-004 / SC-004, REQ-005 / SC-005): the corpus validator.

A consistent synthetic corpus validates; each broken variant refuses with its reason
code and JSON Pointer. The stdlib schema interpreter agrees with jsonschema on the T003
records and probes. The mutation control rewrites the module once per guard (each ``_require``
condition forced true, each ``if`` test and comprehension filter negated) and requires
some case to notice.
"""
from __future__ import annotations

import ast
import copy
import json
from pathlib import Path
import sys
import types
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_harness_task_schemas as S  # noqa: E402  (fixtures and probes only)

from agent_braid import harness_task_corpus as corpus  # noqa: E402

SALT = b"s" * 32
NOW = "2026-11-30T10:00:00Z"
LATER = "2026-12-01T10:00:00Z"
EARLIER = "2026-11-29T10:00:00Z"


def files_for(task_id: str) -> dict[str, bytes]:
    return {"statement.md": f"Statement of {task_id}.\n".encode(), "solution/fix.patch": f"fix {task_id}\n".encode()}


def record_for(task_id, lineage, partition, *, origin="repository-history", spec049=None, stratum="repair"):
    files = files_for(task_id)
    listed = [{"path": p, "sha256": corpus.file_sha256(b)} for p, b in files.items()]
    base = S.task(taskId=task_id, lineage=lineage, partition=partition, stratum=stratum, files=listed,
                  statement=dict(listed[0]), referenceSolutionSha256=listed[1]["sha256"])
    if origin == "synthetic":
        base = S.synthetic_task(**{k: base[k] for k in ("taskId", "lineage", "partition", "stratum", "files",
                                                        "statement", "referenceSolutionSha256")})
        base["provenance"]["spec049LineageId"] = spec049
        base["provenance"]["spec049CaseIds"] = [f"{spec049}-C01-a"]
    return base


def corpus_fixture():
    """(manifest, {recordPath: bytes}, {taskId: (record, files)}) for one consistent corpus."""
    specs = [("har-t001", "lin-01", "discovery", {}), ("har-t002", "lin-01", "discovery", {}),
             ("har-t003", "lin-02", "holdout", {}),
             ("L1-C03-a", "L1", "holdout", {"origin": "synthetic", "spec049": "L1", "stratum": "coordination"}),
             ("L3-C02-a", "L3", "unassigned", {"origin": "synthetic", "spec049": "L3", "stratum": "coordination"})]
    records, tasks, entries = {}, {}, []
    for task_id, lineage, partition, extra in specs:
        record = record_for(task_id, lineage, partition, **extra)
        data = json.dumps(record, sort_keys=True).encode()
        path = f"tasks/{task_id}/task.json"
        records[path] = data
        tasks[task_id] = (record, files_for(task_id))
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
        privateHoldout={"commitments": [corpus.commitment(SALT, b"private one"), corpus.commitment(SALT, b"two")],
                        "lineageCount": 1, "countsByStratum": {"continuity": 0, "coordination": 0, "repair": 2},
                        "countsByQaStatus": {"pending": 2, "qa-incomplete": 0, "qa-passed": 0, "rejected": 0,
                                             "withdrawn": 0}, "useCount": 0})
    return manifest, records, tasks


def edited(manifest, pointer, value=None, delete=False):
    return S.at(manifest, pointer, value, delete=delete)


def repartition(manifest, lineage_index, partition):
    """Move one lineage and its tasks to another partition."""
    result = copy.deepcopy(manifest)
    lineage = result["lineages"][lineage_index]
    lineage["partition"] = partition
    for task in result["tasks"]:
        if task["taskId"] in lineage["taskIds"]:
            task["partition"] = partition
    return result


def cases():
    """(label, expected code or None, expected pointer, call(module)) for every guard."""
    manifest, records, tasks = corpus_fixture()
    record, files = tasks["har-t001"]
    synthetic, _ = tasks["L1-C03-a"]
    out = []

    def add(label, code, pointer, call):
        out.append((label, code, pointer, call))

    # Complete inputs pass.
    add("task", None, None, lambda m: m.validate_task(record, files))
    add("synthetic", None, None, lambda m: m.validate_task(synthetic, tasks["L1-C03-a"][1]))
    add("manifest", None, None, lambda m: m.validate_manifest(manifest, records, LATER, manifest))
    add("qa", None, None, lambda m: m.check_schema(S.qa(), m.QA_SCHEMA))
    add("commitments", None, None,
        lambda m: m.check_private_commitments(manifest, SALT, [b"two", b"private one"]))
    add("use count", None, None, lambda m: m.check_use_count(manifest, 0))
    private = {"p.md": b"x" * 50 + b"\nshort\n" + b"y" * 45 + b"\n"}

    def markers(m):
        return m.private_markers(["har-p001"], private, [b"public line\n" + b"y" * 45])
    add("clean public tree", None, None,
        lambda m: m.check_public([("README.md", b"short and " + b"y" * 45)], markers(m)))

    # Schema interpreter (SC-002 shape, with a reason code and pointer).
    add("unknown key", "schema-unknown-key", "/verdict", lambda m: m.validate_task({**record, "verdict": "pass"}))
    add("missing key", "schema-required", "/canaryId",
        lambda m: m.validate_task(S.at(record, "/canaryId", delete=True)))
    add("wrong type", "schema-type", "/resourceBudget/cpus",
        lambda m: m.validate_task(S.at(record, "/resourceBudget/cpus", "2")))
    add("bool is not integer", "schema-type", "/resourceBudget/cpus",
        lambda m: m.validate_task(S.at(record, "/resourceBudget/cpus", True)))
    add("const", "schema-const", "/format", lambda m: m.validate_task({**record, "format": "x"}))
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
    add("pattern", "schema-pattern", "/taskId", lambda m: m.validate_task({**record, "taskId": "../x"}))
    add("trailing newline", "schema-pattern", "/taskId", lambda m: m.validate_task({**record, "taskId": "har-t001\n"}))
    add("range", "schema-range", "/resourceBudget/cpus", lambda m: m.validate_task(S.at(record, "/resourceBudget/cpus", 0)))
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
    add("bad ref", "schema-ref", "", lambda m: m.check(1, {"$ref": "#/other/x"}, {}))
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

    # Manifest: lineages and partitions (SC-004).
    add("duplicate task", "duplicate-task", "/tasks/1/taskId",
        lambda m: m.validate_manifest(edited(manifest, "/tasks/1", manifest["tasks"][0])))
    add("proportions", "proportions-not-100", "/assignment/proportions",
        lambda m: m.validate_manifest(edited(manifest, "/assignment/proportions/holdout", 41)))
    add("duplicate lineage", "duplicate-lineage", "/lineages/1/lineageId",
        lambda m: m.validate_manifest(edited(manifest, "/lineages/1/lineageId", "lin-01")))
    add("lineage lists unknown task", "unknown-task", "/lineages/1/taskIds/0",
        lambda m: m.validate_manifest(edited(manifest, "/lineages/1/taskIds/0", "har-p999")))
    add("task in two lineages", "task-in-two-lineages", "/lineages/1/taskIds/1",
        lambda m: m.validate_manifest(edited(manifest, "/lineages/1/taskIds", ["har-t003", "har-t001"])))
    add("task without lineage", "task-without-lineage", "/tasks/2/taskId",
        lambda m: m.validate_manifest(edited(manifest, "/lineages", [manifest["lineages"][i] for i in (0, 2, 3)])))
    add("lineage mismatch", "lineage-mismatch", "/tasks/2/lineage",
        lambda m: m.validate_manifest(edited(manifest, "/tasks/2/lineage", "lin-01")))
    add("lineage spans two partitions", "lineage-crosses-partitions", "/tasks/1/partition",
        lambda m: m.validate_manifest(edited(manifest, "/tasks/1/partition", "holdout")))
    add("edge from unknown task", "unknown-task", "/edges/0/from",
        lambda m: m.validate_manifest(edited(manifest, "/edges/0/from", "har-p999")))
    add("edge to unknown task", "unknown-task", "/edges/0/to",
        lambda m: m.validate_manifest(edited(manifest, "/edges/0/to", "har-p999")))
    add("lineage is not a component", "lineages-not-components", "/lineages",
        lambda m: m.validate_manifest(edited(manifest, "/edges", manifest["edges"] + [
            {"from": "har-t002", "to": "har-t003", "relation": "unresolved", "evidence": "undecided"}])))
    add("split component", "lineages-not-components", "/lineages",
        lambda m: m.validate_manifest(edited(manifest, "/edges", [])))

    # SPEC-049 D1.
    l1_split = edited(manifest, "/lineages/1/spec049Lineages", ["L1"])
    add("L1 split", "spec049-lineage-split", "/lineages/2", lambda m: m.validate_manifest(l1_split))
    add("L3 assigned while unresolved", "l3-assigned-while-unresolved", "/lineages/3/partition",
        lambda m: m.validate_manifest(repartition(manifest, 3, "holdout")))
    merged = _merged_l3(manifest)
    add("L3 merged while unresolved", "l3-merged-while-unresolved", "/lineages/2",
        lambda m: m.validate_manifest(repartition(merged, 2, "unassigned")))
    add("resolved L3 joins L1", None, None,
        lambda m: m.validate_manifest(edited(merged, "/spec049/l3Status", "joins-L1")))
    alone = repartition(edited(manifest, "/spec049/l3Status", "stands-alone"), 3, "discovery")
    add("resolved L3 stands alone", None, None, lambda m: m.validate_manifest(alone))
    add("L3 not joined", "l3-not-joined", "/lineages/3",
        lambda m: m.validate_manifest(edited(alone, "/spec049/l3Status", "joins-L1")))
    add("L3 not alone", "l3-not-alone", "/lineages/2",
        lambda m: m.validate_manifest(edited(merged, "/spec049/l3Status", "stands-alone")))
    add("unassigned lineage without L3", "unassigned-lineage", "/lineages/1/partition",
        lambda m: m.validate_manifest(repartition(manifest, 1, "unassigned")))
    l4 = _with_l4(manifest)
    add("L4 held out when it qualifies", None, None,
        lambda m: m.validate_manifest(edited(l4, "/spec049/l4Qualifies", True)))
    add("L4 held out unqualified", "l4-held-out-unqualified", "/lineages/4/partition",
        lambda m: m.validate_manifest(l4))

    # Records behind the manifest.
    add("record missing", "record-missing", "/tasks/0/recordPath",
        lambda m: m.validate_manifest(manifest, {k: v for k, v in records.items() if "har-t001" not in k}))
    add("record hash", "hash-mismatch", "/tasks/0/recordSha256",
        lambda m: m.validate_manifest(manifest, {**records, "tasks/har-t001/task.json": b"{}"}))
    bad = b"not json"
    add("record not JSON", "record-not-json", "/tasks/0/recordPath",
        lambda m: m.validate_manifest(_rehashed(manifest, 0, bad), {**records, "tasks/har-t001/task.json": bad}))
    invalid = json.dumps({**record, "verdict": 1}).encode()
    add("record invalid", "record-invalid", "/tasks/0/recordPath",
        lambda m: m.validate_manifest(_rehashed(manifest, 0, invalid),
                                      {**records, "tasks/har-t001/task.json": invalid}))
    other = json.dumps({**record, "qaStatus": "qa-passed"}, sort_keys=True).encode()
    add("record disagrees", "record-disagrees", "/tasks/0/qaStatus",
        lambda m: m.validate_manifest(_rehashed(manifest, 0, other), {**records, "tasks/har-t001/task.json": other}))
    undeclared = edited(manifest, "/lineages/2/spec049Lineages", [])
    add("SPEC-049 lineage undeclared", "spec049-lineage-undeclared", "/tasks/3/lineage",
        lambda m: m.validate_manifest(undeclared, records))

    # Partition before any outcome.
    add("assigned after outcome", "assigned-after-outcome", "/assignment/assignedAt",
        lambda m: m.validate_manifest(manifest, None, EARLIER))
    add("assigned at outcome time", "assigned-after-outcome", "/assignment/assignedAt",
        lambda m: m.validate_manifest(manifest, None, NOW))
    moved = repartition(manifest, 1, "discovery")
    add("partition changed after outcome", "partition-after-outcome", "/tasks/2/partition",
        lambda m: m.validate_manifest(moved, None, LATER, manifest))
    add("partition changed before any outcome", None, None, lambda m: m.validate_manifest(moved, None, None, manifest))
    reseeded = edited(manifest, "/assignment/seed", 7)
    add("assignment changed after outcome", "partition-after-outcome", "/assignment",
        lambda m: m.validate_manifest(reseeded, None, LATER, manifest))

    # Private split (SC-005).
    add("private counts disagree", "private-counts-disagree", "/privateHoldout/countsByQaStatus",
        lambda m: m.validate_manifest(edited(manifest, "/privateHoldout/countsByQaStatus/pending", 3)))
    add("private tasks without lineage", "private-lineage-count", "/privateHoldout/lineageCount",
        lambda m: m.validate_manifest(edited(manifest, "/privateHoldout/lineageCount", 0)))
    add("more private lineages than tasks", "private-lineage-count", "/privateHoldout/lineageCount",
        lambda m: m.validate_manifest(edited(manifest, "/privateHoldout/lineageCount", 3)))
    add("private tasks without commitments", "private-commitments", "/privateHoldout/commitments",
        lambda m: m.validate_manifest(edited(manifest, "/privateHoldout/commitments", [])))
    add("weak salt", "weak-salt", "", lambda m: m.commitment(b"short", b"x"))
    add("salt not bytes", "weak-salt", "", lambda m: m.commitment("s" * 32, b"x"))
    add("commitments mismatch", "commitments-mismatch", "/privateHoldout/commitments",
        lambda m: m.check_private_commitments(manifest, SALT, [b"two", b"private 1"]))
    add("plain hash is not a commitment", "commitments-mismatch", "/privateHoldout/commitments",
        lambda m: m.check_private_commitments(
            edited(manifest, "/privateHoldout/commitments",
                   [corpus.file_sha256(b"private one"), corpus.file_sha256(b"two")]), SALT, [b"private one", b"two"]))
    add("use count", "use-count-mismatch", "/privateHoldout/useCount", lambda m: m.check_use_count(manifest, 1))
    add("use count type", "use-count-mismatch", "/privateHoldout/useCount", lambda m: m.check_use_count(manifest, False))
    add("planted private line", "private-bytes-in-public", "",
        lambda m: m.check_public([("docs/a.md", b"prefix " + b"x" * 50 + b" suffix")], markers(m)))
    add("planted plain hash", "private-bytes-in-public", "",
        lambda m: m.check_public([("ctx", corpus.file_sha256(private["p.md"]).encode())], markers(m)))
    add("planted private id", "private-bytes-in-public", "",
        lambda m: m.check_public([("history:abc", b"task har-p001 failed")], markers(m)))
    add("authorization is not an integer", "schema-const", "/executionAuthorization",
        lambda m: m.validate_task({**record, "executionAuthorization": 0}))
    return out


def _rehashed(manifest, index, data):
    return edited(manifest, f"/tasks/{index}/recordSha256", corpus.file_sha256(data))


def _merged_l3(manifest):
    """L3 joined into the L1 lineage by a resolved edge."""
    result = copy.deepcopy(manifest)
    result["lineages"] = result["lineages"][:2] + [
        {"lineageId": "L1", "partition": "holdout", "spec049Lineages": ["L1", "L3"],
         "taskIds": ["L1-C03-a", "L3-C02-a"]}]
    result["tasks"][4].update(lineage="L1", partition="holdout")
    result["edges"].append({"from": "L1-C03-a", "to": "L3-C02-a", "relation": "shared-fixture",
                            "evidence": "same GitRuntimeTests.setUp base"})
    return result


def _with_l4(manifest):
    result = copy.deepcopy(manifest)
    result["tasks"].append({"taskId": "L4-C04-a", "lineage": "L4", "stratum": "continuity", "partition": "holdout",
                            "qaStatus": "pending", "recordPath": "tasks/L4-C04-a/task.json", "recordSha256": S.HEX})
    result["lineages"].append({"lineageId": "L4", "partition": "holdout", "spec049Lineages": ["L4"],
                               "taskIds": ["L4-C04-a"]})
    return result


def run_case(module, code, pointer, call):
    """None when the case behaves as expected, otherwise a short failure text."""
    try:
        call(module)
    except module.CorpusError as error:
        if code is None:
            return f"refused {error.code} at {error.pointer}"
        if (error.code, error.pointer) != (code, pointer):
            return f"got {error.code} at {error.pointer}"
        return None
    except Exception as error:  # a guard that stops a crash counts as noticed
        return f"crashed with {type(error).__name__}"
    return None if code is None else "accepted"


class CorpusValidatorTests(unittest.TestCase):
    def test_cases(self):
        for label, code, pointer, call in cases():
            with self.subTest(label):
                self.assertIsNone(run_case(corpus, code, pointer, call))

    def test_lineages_are_components(self):
        edges = [{"from": "a", "to": "b"}, {"from": "c", "to": "b"}, {"from": "d", "to": "e"}]
        self.assertEqual(corpus.components("abcdef", edges),
                         [frozenset("abc"), frozenset("de"), frozenset("f")])
        self.assertEqual(corpus.components("abcdef", reversed(edges)), corpus.components("abcdef", edges))

    def test_private_markers(self):
        long_private = b"p" * 40
        shared = b"s" * 45
        markers = corpus.private_markers(["har-p001"], {"a": long_private + b"\n" + shared + b"\n" + b"q" * 39},
                                         [b"public\n  " + shared + b"  \n"])
        self.assertIn(long_private, markers)
        self.assertNotIn(shared, markers)  # occurs in the public tree
        self.assertNotIn(b"q" * 39, markers)  # shorter than 40 characters
        self.assertIn(b"har-p001", markers)
        self.assertEqual(corpus.scan_public([("b", b"x"), ("a", b"..har-p001..")], markers), ["a"])

    def test_commitment_is_salted(self):
        self.assertEqual(corpus.commitment(SALT, b"data"), corpus.file_sha256(SALT + b"data"))
        self.assertNotEqual(corpus.commitment(SALT, b"data"), corpus.file_sha256(b"data"))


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
            for index, record in enumerate(records):
                if index % 3 and index >= len(S.POSITIVES[name]()) + len(S.NAMED_NEGATIVES[name]()):
                    continue  # every third generated probe keeps the run short
                with self.subTest(schema=name, index=index):
                    self.assertEqual(corpus._matches(record, schema, schema, ""), reference.is_valid(record))


def mutants(original):
    """(label, module) per guard of ``original``: each ``_require`` condition forced true, each
    ``if`` test and comprehension filter negated."""
    source = Path(original.__file__).read_text()
    sites = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "_require":
            sites.append(("require", node.lineno, node.col_offset))
        elif isinstance(node, (ast.If, ast.IfExp)):
            sites.append(("if", node.lineno, node.col_offset))
        elif isinstance(node, ast.comprehension):
            sites.extend(("filter", f.lineno, f.col_offset) for f in node.ifs)
    for kind, line, column in sites:
        tree = ast.parse(source)
        for node in ast.walk(tree):
            if kind == "filter" and isinstance(node, ast.comprehension):
                hits = [i for i, f in enumerate(node.ifs) if (f.lineno, f.col_offset) == (line, column)]
                if hits:
                    node.ifs[hits[0]] = ast.copy_location(ast.UnaryOp(ast.Not(), node.ifs[hits[0]]), node.ifs[hits[0]])
                    break
            elif (getattr(node, "lineno", None), getattr(node, "col_offset", None)) == (line, column):
                if kind == "require" and isinstance(node, ast.Call):
                    node.args[0] = ast.copy_location(ast.Constant(True), node.args[0])
                    break
                if kind == "if" and isinstance(node, (ast.If, ast.IfExp)):
                    node.test = ast.copy_location(ast.UnaryOp(ast.Not(), node.test), node.test)
                    break
        ast.fix_missing_locations(tree)
        name = original.__name__ + "_mutant"
        module = types.ModuleType(name)
        module.__file__, module.__package__ = original.__file__, original.__package__
        sys.modules[name] = module  # dataclasses look their module up by name
        try:
            exec(compile(tree, original.__file__, "exec"), module.__dict__)
        finally:
            del sys.modules[name]
        yield f"{kind} at line {line}", module


GUARD_SITES = 93  # pinned: a new or removed guard must change this on purpose


class MutationControlTests(unittest.TestCase):
    def test_every_guard_is_needed(self):
        """procedure_002/004/005 negative control: disabling any guard makes some case fail."""
        all_cases = cases()
        labels, survivors = [], []
        for label, module in mutants(corpus):
            labels.append(label)
            if all(run_case(module, code, pointer, call) is None for _, code, pointer, call in all_cases):
                survivors.append(label)
        self.assertEqual(survivors, [])
        self.assertEqual(len(labels), GUARD_SITES)


if __name__ == "__main__":
    unittest.main()
