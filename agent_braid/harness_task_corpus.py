# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-082 T004: validate harness evaluation task records and the public corpus manifest.

Pure checks over records the caller supplies: shape against the versioned schemas
(``schemas/0.3.0-experimental``), file hashes, origin-specific provenance,
lineage-partition coherence with lineages recomputed from the recorded edges, the
SPEC-049 D1 rules, no partition change after an outcome, and the REQ-005 private scan.
Every refusal is a ``CorpusError`` with a fixed reason code and a JSON Pointer; it never
echoes record content. Nothing here reads the private store, runs a task or grants
anything (``executionAuthorization`` is false on every record).
"""
from __future__ import annotations

from collections.abc import Iterable, Mapping
from hashlib import sha256
import json
from pathlib import Path
import re
from typing import Any

SCHEMA_DIR = Path(__file__).resolve().parents[1] / "schemas/0.3.0-experimental"
TASK_SCHEMA = "harness-task.schema.json"
MANIFEST_SCHEMA = "harness-corpus-manifest.schema.json"
QA_SCHEMA = "harness-task-qa.schema.json"
MIN_PRIVATE_LINE = 40  # REQ-005: shorter private lines are not scanned
_TYPES = {"object": dict, "array": list, "string": str, "boolean": bool, "null": type(None)}


class CorpusError(ValueError):
    """A refusal: fixed reason code and JSON Pointer, without record content."""

    def __init__(self, code: str, pointer: str = "") -> None:
        self.code, self.pointer = code, pointer
        super().__init__(f"{code} at {pointer or '/'}")


def _require(condition: bool, code: str, pointer: str = "") -> None:
    if not condition:
        raise CorpusError(code, pointer)


def _escape(key: str) -> str:
    return key.replace("~", "~0").replace("/", "~1")


# --- schema subset interpreter -----------------------------------------------------------


def load_schema(name: str) -> dict:
    try:
        return json.loads((SCHEMA_DIR / name).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise CorpusError("schema-missing") from None


def _is_type(value: Any, name: str) -> bool:
    if name == "integer":
        return type(value) is int
    if name == "number":
        return type(value) in (int, float)
    return type(value) is _TYPES[name]


def _equal(left: Any, right: Any) -> bool:
    # JSON equality: 1 and 1.0 are equal, True and 1 are not.
    if type(left) is bool or type(right) is bool:
        return type(left) is type(right) and left == right
    if isinstance(left, (int, float)) and isinstance(right, (int, float)):
        return left == right
    if type(left) is not type(right):
        return False
    if isinstance(left, list):
        return len(left) == len(right) and all(_equal(a, b) for a, b in zip(left, right))
    if isinstance(left, dict):
        return left.keys() == right.keys() and all(_equal(left[k], right[k]) for k in left)
    return left == right


def _matches(value: Any, schema: Mapping, root: Mapping, pointer: str) -> bool:
    try:
        check(value, schema, root, pointer)
        return True
    except CorpusError:
        return False


def _pattern(pattern: str, value: str) -> bool:
    match = re.search(pattern, value)
    # ECMA-262 ``$`` is the end of input; Python's also matches before a final newline.
    return match is not None and (not pattern.endswith("$") or not value.endswith("\n"))


def check(value: Any, schema: Mapping, root: Mapping, pointer: str = "") -> None:
    """Interpreter for the keyword subset the SPEC-082 schemas use, not for arbitrary schemas."""
    if "$ref" in schema:
        ref = schema["$ref"]
        _require(ref.startswith("#/$defs/") and ref.count("/") == 2, "schema-ref", pointer)
        check(value, root["$defs"][ref.split("/")[-1]], root, pointer)
    if "type" in schema:
        names = schema["type"] if isinstance(schema["type"], list) else [schema["type"]]
        _require(any(_is_type(value, n) for n in names), "schema-type", pointer)
    if "const" in schema:
        _require(_equal(value, schema["const"]), "schema-const", pointer)
    if "enum" in schema:
        _require(any(_equal(value, x) for x in schema["enum"]), "schema-enum", pointer)
    if type(value) is dict:
        for key in schema.get("required", ()):
            _require(key in value, "schema-required", f"{pointer}/{_escape(key)}")
        properties = schema.get("properties", {})
        if schema.get("additionalProperties") is False:
            for key in value:
                _require(key in properties, "schema-unknown-key", f"{pointer}/{_escape(key)}")
        for key, definition in properties.items():
            if key in value:
                check(value[key], definition, root, f"{pointer}/{_escape(key)}")
    if type(value) is list:
        _require(len(value) >= schema.get("minItems", 0), "schema-min-items", pointer)
        _require(len(value) <= schema.get("maxItems", len(value)), "schema-max-items", pointer)
        if schema.get("uniqueItems"):
            seen = [json.dumps(item, sort_keys=True) for item in value]
            _require(len(set(seen)) == len(seen), "schema-unique-items", pointer)
        if "items" in schema:
            for index, item in enumerate(value):
                check(item, schema["items"], root, f"{pointer}/{index}")
        if "contains" in schema:
            count = sum(_matches(item, schema["contains"], root, pointer) for item in value)
            _require(schema.get("minContains", 1) <= count <= schema.get("maxContains", count),
                     "schema-contains", pointer)
    if type(value) is str:
        _require(len(value) >= schema.get("minLength", 0), "schema-min-length", pointer)
        _require(len(value) <= schema.get("maxLength", len(value)), "schema-max-length", pointer)
        if "pattern" in schema:
            _require(_pattern(schema["pattern"], value), "schema-pattern", pointer)
    if type(value) in (int, float):
        _require(schema.get("minimum", value) <= value <= schema.get("maximum", value), "schema-range", pointer)
    for child in schema.get("allOf", ()):
        check(value, child, root, pointer)
    if "oneOf" in schema:
        _require(sum(_matches(value, s, root, pointer) for s in schema["oneOf"]) == 1, "schema-one-of", pointer)
    if "not" in schema:
        _require(not _matches(value, schema["not"], root, pointer), "schema-not", pointer)
    if "if" in schema:
        branch = "then" if _matches(value, schema["if"], root, pointer) else "else"
        if branch in schema:
            check(value, schema[branch], root, pointer)


def check_schema(value: Any, name: str) -> None:
    schema = load_schema(name)
    check(value, schema, schema)


# --- task records ------------------------------------------------------------------------


def file_sha256(data: bytes) -> str:
    return sha256(data).hexdigest()


def validate_task(record: Any, files: Mapping[str, bytes] | None = None) -> None:
    """Refuse a task record that breaks the schema or the record-level rules.

    ``files`` maps each listed path to its bytes; when given, every hash must match.
    """
    check_schema(record, TASK_SCHEMA)
    listed = record["files"]
    paths = [f["path"] for f in listed]
    for index, path in enumerate(paths):
        _require(path not in paths[:index], "duplicate-file", f"/files/{index}/path")
    by_path = {f["path"]: f["sha256"] for f in listed}
    _require(by_path.get(record["statement"]["path"]) == record["statement"]["sha256"],
             "statement-not-listed", "/statement")
    _require(record["referenceSolutionSha256"] in by_path.values(), "solution-not-listed",
             "/referenceSolutionSha256")
    provenance = record["provenance"]
    if record["origin"] == "synthetic":
        prefix = provenance["spec049LineageId"] + "-"
        for index, case in enumerate(provenance["spec049CaseIds"]):
            _require(case.startswith(prefix), "case-lineage-mismatch", f"/provenance/spec049CaseIds/{index}")
    if files is not None:
        _require(set(files) == set(paths), "files-mismatch", "/files")
        for index, entry in enumerate(listed):
            _require(file_sha256(files[entry["path"]]) == entry["sha256"], "hash-mismatch",
                     f"/files/{index}/sha256")


# --- lineages and the manifest -----------------------------------------------------------


def components(task_ids: Iterable[str], edges: Iterable[Mapping]) -> list[frozenset[str]]:
    """Connected components of the relation graph (REQ-004), sorted by their least id."""
    parent = {t: t for t in task_ids}

    def find(node: str) -> str:
        while parent[node] != node:
            parent[node] = parent[parent[node]]
            node = parent[node]
        return node

    for edge in edges:
        a, b = find(edge["from"]), find(edge["to"])
        if a != b:
            parent[max(a, b)] = min(a, b)
    groups: dict[str, set[str]] = {}
    for node in parent:
        groups.setdefault(find(node), set()).add(node)
    return sorted((frozenset(g) for g in groups.values()), key=min)


def validate_manifest(manifest: Any, records: Mapping[str, bytes] | None = None,
                      first_outcome_at: str | None = None, previous: Any = None) -> None:
    """Refuse a public manifest that breaks the schema, REQ-004 lineage rules or SPEC-049 D1.

    ``records`` maps each task's recordPath to its bytes; ``first_outcome_at`` is the
    earliest QA or trial outcome time (UTC, the schema's timestamp form) or None when no
    outcome exists; ``previous`` is the last manifest before this one.
    """
    check_schema(manifest, MANIFEST_SCHEMA)
    tasks, lineages = manifest["tasks"], manifest["lineages"]
    ids = [t["taskId"] for t in tasks]
    for index, task_id in enumerate(ids):
        _require(task_id not in ids[:index], "duplicate-task", f"/tasks/{index}/taskId")
    proportions = manifest["assignment"]["proportions"]
    _require(sum(proportions.values()) == 100, "proportions-not-100", "/assignment/proportions")

    owner: dict[str, int] = {}
    names = [lineage["lineageId"] for lineage in lineages]
    for li, lineage in enumerate(lineages):
        _require(lineage["lineageId"] not in names[:li], "duplicate-lineage", f"/lineages/{li}/lineageId")
        for ti, task_id in enumerate(lineage["taskIds"]):
            pointer = f"/lineages/{li}/taskIds/{ti}"
            _require(task_id in ids, "unknown-task", pointer)
            _require(task_id not in owner, "task-in-two-lineages", pointer)
            owner[task_id] = li
    for index, task in enumerate(tasks):
        _require(task["taskId"] in owner, "task-without-lineage", f"/tasks/{index}/taskId")
        lineage = lineages[owner[task["taskId"]]]
        _require(task["lineage"] == lineage["lineageId"], "lineage-mismatch", f"/tasks/{index}/lineage")
        _require(task["partition"] == lineage["partition"], "lineage-crosses-partitions",
                 f"/tasks/{index}/partition")
    for index, edge in enumerate(manifest["edges"]):
        for end in ("from", "to"):
            _require(edge[end] in ids, "unknown-task", f"/edges/{index}/{end}")
    recomputed = components(ids, manifest["edges"])
    listed = sorted((frozenset(lineage["taskIds"]) for lineage in lineages), key=min)
    _require(recomputed == listed, "lineages-not-components", "/lineages")

    _check_spec049(manifest)
    _check_private_counts(manifest["privateHoldout"])
    if records is not None:
        for index, task in enumerate(tasks):
            _check_record(task, records.get(task["recordPath"]), lineages[owner[task["taskId"]]], index)
    assigned = manifest["assignment"]["assignedAt"]
    if first_outcome_at is not None:
        # The schema's fixed-width UTC form orders correctly as text.
        _require(assigned < first_outcome_at, "assigned-after-outcome", "/assignment/assignedAt")
    if previous is not None and first_outcome_at is not None:
        check_schema(previous, MANIFEST_SCHEMA)
        before = {t["taskId"]: t["partition"] for t in previous["tasks"]}
        for index, task in enumerate(tasks):
            _require(before.get(task["taskId"], task["partition"]) == task["partition"],
                     "partition-after-outcome", f"/tasks/{index}/partition")
        _require(previous["assignment"] == manifest["assignment"], "partition-after-outcome", "/assignment")


def _check_record(entry: Mapping, data: bytes | None, lineage: Mapping, index: int) -> None:
    """The task record behind a manifest entry: bytes, identity and lineage agree."""
    pointer = f"/tasks/{index}"
    _require(data is not None, "record-missing", pointer + "/recordPath")
    _require(file_sha256(data) == entry["recordSha256"], "hash-mismatch", pointer + "/recordSha256")
    try:
        record = json.loads(data)
    except ValueError:
        raise CorpusError("record-not-json", pointer + "/recordPath") from None
    try:
        validate_task(record)
    except CorpusError:
        raise CorpusError("record-invalid", pointer + "/recordPath") from None
    for key in ("taskId", "lineage", "stratum", "partition", "qaStatus"):
        _require(record[key] == entry[key], "record-disagrees", f"{pointer}/{key}")
    if record["origin"] == "synthetic":
        _require(record["provenance"]["spec049LineageId"] in lineage["spec049Lineages"],
                 "spec049-lineage-undeclared", pointer + "/lineage")


def _check_spec049(manifest: Mapping) -> None:
    """SPEC-049 D1: L1 never split; L3 unassigned until resolved; L4 held out only if it qualifies."""
    status, qualifies = manifest["spec049"]["l3Status"], manifest["spec049"]["l4Qualifies"]
    holding = {name: [i for i, lineage in enumerate(manifest["lineages"]) if name in lineage["spec049Lineages"]]
               for name in ("L1", "L2", "L3", "L4")}
    for name, indices in holding.items():
        _require(len(indices) <= 1, "spec049-lineage-split", f"/lineages/{indices[-1] if indices else 0}")
    lineages = manifest["lineages"]
    if holding["L3"]:
        index = holding["L3"][0]
        l3 = lineages[index]
        pointer = f"/lineages/{index}"
        if status == "unresolved":
            _require(l3["partition"] == "unassigned", "l3-assigned-while-unresolved", pointer + "/partition")
            _require("L1" not in l3["spec049Lineages"], "l3-merged-while-unresolved", pointer)
        elif status == "joins-L1":
            _require("L1" in l3["spec049Lineages"], "l3-not-joined", pointer)
        else:
            _require("L1" not in l3["spec049Lineages"], "l3-not-alone", pointer)
    for index, lineage in enumerate(lineages):
        if lineage["partition"] == "unassigned":
            _require("L3" in lineage["spec049Lineages"] and status == "unresolved", "unassigned-lineage",
                     f"/lineages/{index}/partition")
    if holding["L4"] and lineages[holding["L4"][0]]["partition"] == "holdout":
        _require(qualifies, "l4-held-out-unqualified", f"/lineages/{holding['L4'][0]}/partition")


def _check_private_counts(private: Mapping) -> None:
    by_stratum, by_status = sum(private["countsByStratum"].values()), sum(private["countsByQaStatus"].values())
    _require(by_stratum == by_status, "private-counts-disagree", "/privateHoldout/countsByQaStatus")
    _require((by_stratum == 0) == (private["lineageCount"] == 0), "private-lineage-count",
             "/privateHoldout/lineageCount")
    _require(private["lineageCount"] <= by_stratum, "private-lineage-count", "/privateHoldout/lineageCount")
    _require((by_stratum == 0) == (not private["commitments"]), "private-commitments", "/privateHoldout/commitments")


# --- REQ-005 private split ---------------------------------------------------------------


def commitment(salt: bytes, data: bytes) -> str:
    """Salted commitment: SHA-256 over the secret salt followed by the file bytes."""
    _require(isinstance(salt, bytes) and len(salt) >= 16, "weak-salt")
    return sha256(salt + data).hexdigest()


def check_private_commitments(manifest: Mapping, salt: bytes, private_files: Iterable[bytes]) -> None:
    """The manifest's commitments are exactly the salted commitments of the private files."""
    expected = sorted(commitment(salt, data) for data in private_files)
    _require(sorted(manifest["privateHoldout"]["commitments"]) == expected, "commitments-mismatch",
             "/privateHoldout/commitments")


def check_use_count(manifest: Mapping, evaluations: int) -> None:
    _require(type(evaluations) is int and manifest["privateHoldout"]["useCount"] == evaluations,
             "use-count-mismatch", "/privateHoldout/useCount")


def private_markers(private_ids: Iterable[str], private_files: Mapping[str, bytes],
                    public_text: Iterable[bytes]) -> set[bytes]:
    """What must never appear in public bytes (REQ-005).

    Private task ids, the plain SHA-256 of every private file, and every private-file line
    of at least 40 characters that does not occur in the public tree at the corpus commit.
    """
    public_lines = {line.strip() for blob in public_text for line in blob.splitlines()}
    markers = {i.encode() for i in private_ids}
    for data in private_files.values():
        markers.add(file_sha256(data).encode())
        for line in data.splitlines():
            line = line.strip()
            if len(line) >= MIN_PRIVATE_LINE and line not in public_lines:
                markers.add(line)
    return markers


def scan_public(blobs: Iterable[tuple[str, bytes]], markers: set[bytes]) -> list[str]:
    """Names of the public blobs (tree files, history objects, optimizer context) holding a marker."""
    return sorted({name for name, data in blobs if any(m in data for m in markers)})


def check_public(blobs: Iterable[tuple[str, bytes]], markers: set[bytes]) -> None:
    _require(not scan_public(blobs, markers), "private-bytes-in-public")
