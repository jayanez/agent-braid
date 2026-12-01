# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-082 T006: propose lineages and partitions for the inventory candidates (dry run).

Lineages are the connected components of the REQ-004 relation edges (shared fixing PR,
shared spec feature, shared test module or fixture file under ``tests/``). Each
candidate gets a stratum with recorded evidence. Whole lineages are assigned to
``discovery``, ``holdout`` and ``private-holdout`` per stratum with an explicit seed;
a split that misses a target by more than the tolerance refuses with the counts.

The command only proposes. It reads the frozen inventory and local Git history, never
writes inside the repository and never freezes anything: the owner freezes the
assignment (T006), and the private store and its salt belong to T007. The manifest
candidate's commitments use a throwaway salt that is not kept, so they only show that
the candidate passes the T004 validator.
"""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import random
import re
import sys
from typing import Iterable, Mapping

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
from agent_braid import harness_task_corpus as corpus  # noqa: E402
import har_corpus_inventory as inventory  # noqa: E402

INVENTORY = inventory.CORPUS / "inventory.json"
METHOD = "stratified-by-lineage/v0.1"
PARTITIONS = ("discovery", "holdout", "private-holdout")
REPAIR_EVIDENCE = ("repository-history candidate: one fix-type pull request (selection rule step 2) "
                   "whose single fixing commit carries a counted fail-to-pass test (step 13)")


class PartitionError(ValueError):
    """A refusal with a stable reason code and a short detail."""

    def __init__(self, code: str, detail: str = "") -> None:
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code, self.detail = code, detail


def _canonical(value) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode("utf-8")


def _digest(value) -> str:
    return sha256(_canonical(value)).hexdigest()


# --- relation edges and lineages (REQ-004) ------------------------------------------------


def task_id(pr: int) -> str:
    return f"pr-{pr}"


def task_input(entry: Mapping, test_paths: Iterable[str]) -> dict:
    """The relation facts of one candidate: its PR, spec features and changed ``tests/`` paths."""
    paths = sorted(set(test_paths))
    for path in paths:
        if not inventory.is_test_path(path):
            raise PartitionError("relation-path-outside-tests", path)
    return {"taskId": task_id(entry["pr"]), "pr": entry["pr"], "specFeatures": sorted(entry["specFeatures"]),
            "testPaths": paths}


def build_edges(tasks: list[Mapping]) -> list[dict]:
    """One edge per related pair and relation, with the shared values as evidence, in a fixed order."""
    edges = []
    ordered = sorted(tasks, key=lambda t: t["pr"])
    for i, a in enumerate(ordered):
        for b in ordered[i + 1:]:
            shared = {
                "shared-pr": [str(a["pr"])] if a["pr"] == b["pr"] else [],
                "shared-spec": sorted(set(a["specFeatures"]) & set(b["specFeatures"])),
                "shared-fixture": sorted(set(a["testPaths"]) & set(b["testPaths"])),
            }
            for relation, values in shared.items():
                if values:
                    edges.append({"from": a["taskId"], "to": b["taskId"], "relation": relation,
                                  "evidence": ", ".join(values)[:1024]})
    return edges


def bridge_candidates(tasks: list[Mapping], edges: list[Mapping]) -> list[str]:
    """The candidate the REQ-004 amendment of 2026-12-01 keeps as its own lineage, if any.

    A candidate qualifies when it has no ``shared-pr`` or ``unresolved`` edge and, once it
    is removed from the graph, its ``shared-spec`` neighbours alone lie in two or more
    lineages: its shared spec features connect otherwise separate lineages. The owner
    amended REQ-004 for one such candidate, so more than one refuses
    (``bridge-not-unique``) instead of widening the exception. Each candidate is tested
    against the full graph; qualification never cascades.
    """
    ids = [t["taskId"] for t in sorted(tasks, key=lambda t: t["pr"])]
    bridges = []
    for node in ids:
        touching = [e for e in edges if node in (e["from"], e["to"])]
        if any(e["relation"] in ("shared-pr", "unresolved") for e in touching):
            continue
        spec_neighbours = {e["to"] if e["from"] == node else e["from"]
                           for e in touching if e["relation"] == "shared-spec"}
        groups = corpus.components((t for t in ids if t != node),
                                   [e for e in edges if node not in (e["from"], e["to"])])
        if sum(1 for g in groups if g & spec_neighbours) >= 2:
            bridges.append(node)
    if len(bridges) > 1:
        raise PartitionError("bridge-not-unique", f"{len(bridges)} candidates meet the bridge criterion")
    return bridges


def split_bridge_edges(edges: list[Mapping], bridges: Iterable[str]) -> tuple[list[Mapping], list[Mapping]]:
    """Edges that build lineages, and every edge of the bridge, recorded but not merged."""
    marked = set(bridges)
    kept = [e for e in edges if not marked & {e["from"], e["to"]}]
    return kept, [e for e in edges if marked & {e["from"], e["to"]}]


def build_lineages(tasks: list[Mapping], edges: list[Mapping]) -> list[dict]:
    groups = corpus.components((t["taskId"] for t in tasks), edges)
    order = {t["taskId"]: t["pr"] for t in tasks}
    groups.sort(key=lambda g: min(order[t] for t in g))
    return [{"lineageId": f"lineage-{index + 1:02d}", "taskIds": sorted(g, key=order.get), "spec049Lineages": []}
            for index, g in enumerate(groups)]


# --- strata (OD-2) ------------------------------------------------------------------------


def stratum_of(entry: Mapping) -> tuple[str, str]:
    """The stratum of a repository-history candidate and its evidence.

    OD-2 names ``repair`` for single-change fixes; an inventory candidate is exactly one
    fix-type pull request. ``continuity`` and ``coordination`` are the SPEC-049 strata
    and come with SPEC-049 synthetic tasks, which the inventory does not contain.
    """
    if entry.get("status") != "candidate" or not inventory.FIX_SUBJECT.match(entry.get("subject", "")):
        raise PartitionError("stratum-undecidable", f"pr {entry.get('pr')}")
    return "repair", REPAIR_EVIDENCE


def lineage_stratum(lineage: Mapping, strata: Mapping[str, str]) -> str:
    found = {strata[t] for t in lineage["taskIds"]}
    if len(found) != 1:
        raise PartitionError("lineage-mixes-strata", lineage["lineageId"])
    return found.pop()


# --- seeded stratified assignment ---------------------------------------------------------


def _check_inputs(proportions: Mapping[str, int], seed, tolerance) -> None:
    if type(tolerance) not in (int, float) or not (math.isfinite(tolerance) and 0 <= tolerance <= 100):
        raise PartitionError("invalid-tolerance", repr(tolerance))
    if set(proportions) != set(PARTITIONS) or sum(proportions.values()) != 100 \
            or any(type(v) is not int or v < 0 for v in proportions.values()):
        raise PartitionError("proportions-not-100", json.dumps(proportions, sort_keys=True))
    if type(seed) is not int or not 0 <= seed < 2 ** 64:
        raise PartitionError("invalid-seed", repr(seed))


def assign(lineages: list[Mapping], proportions: Mapping[str, int], seed: int, tolerance: float,
           l3_status: str = "unresolved", l4_qualifies: bool = False) -> dict[str, str]:
    """Partition per lineage id. Within each stratum, lineages go largest first (equal sizes
    in seeded order) to the allowed partition furthest below its task target; ties go in
    PARTITIONS order. SPEC-049 D1: an unresolved L3 stays unassigned and an unqualified L4
    is never held out. Refuses when a partition with a positive share ends empty or its
    task share misses the target by more than ``tolerance`` percentage points."""
    _check_inputs(proportions, seed, tolerance)
    rng = random.Random(seed)
    keys = {l["lineageId"]: rng.random() for l in sorted(lineages, key=lambda l: l["lineageId"])}
    result: dict[str, str] = {}
    for stratum in sorted({l["stratum"] for l in lineages}):
        members = [l for l in lineages if l["stratum"] == stratum]
        open_ = []
        for lineage in members:
            if "L3" in lineage["spec049Lineages"] and l3_status == "unresolved":
                result[lineage["lineageId"]] = "unassigned"
            else:
                open_.append(lineage)
        total = sum(len(l["taskIds"]) for l in open_)
        target = {p: proportions[p] * total / 100 for p in PARTITIONS}
        have = dict.fromkeys(PARTITIONS, 0)
        for lineage in sorted(open_, key=lambda l: (-len(l["taskIds"]), keys[l["lineageId"]])):
            allowed = [p for p in PARTITIONS if proportions[p] > 0
                       and not (p == "holdout" and "L4" in lineage["spec049Lineages"] and not l4_qualifies)]
            choice = max(allowed, key=lambda p: (target[p] - have[p], -PARTITIONS.index(p)))
            result[lineage["lineageId"]] = choice
            have[choice] += len(lineage["taskIds"])
        misses = [f"{p} {have[p]}/{total} vs {proportions[p]}%" for p in PARTITIONS if proportions[p] > 0 and (
            have[p] == 0 or abs(100 * have[p] / total - proportions[p]) > tolerance)] if total else []
        if misses:
            raise PartitionError("target-unmet", f"stratum {stratum}: " + "; ".join(misses))
    return result


def task_counts(lineages: list[Mapping], partitions: Mapping[str, str]) -> dict[str, int]:
    counts = dict.fromkeys((*PARTITIONS, "unassigned"), 0)
    for lineage in lineages:
        counts[partitions[lineage["lineageId"]]] += len(lineage["taskIds"])
    return counts


# --- proposal and manifest candidate ------------------------------------------------------


def build_proposal(entries: list[Mapping], test_paths: Mapping[int, Iterable[str]], *, seed: int,
                   proportions: Mapping[str, int], tolerance: float, selection_rule_sha256: str,
                   assigned_at: str) -> dict:
    """Edges, lineages, strata, the seeded assignment, a validator-accepted draft manifest
    candidate and a count-only summary. ``privateTaskIds`` is for the caller's eyes only."""
    tasks = [task_input(e, test_paths[e["pr"]]) for e in entries]
    all_edges = build_edges(tasks)
    bridges = bridge_candidates(tasks, all_edges)
    edges, bridge_edges = split_bridge_edges(all_edges, bridges)
    lineages = build_lineages(tasks, edges)
    strata = {task_id(e["pr"]): stratum_of(e) for e in entries}
    for lineage in lineages:
        lineage["stratum"] = lineage_stratum(lineage, {t: s for t, (s, _) in strata.items()})
    partitions = assign(lineages, proportions, seed, tolerance)
    owner = {t: l for l in lineages for t in l["taskIds"]}
    private = [l for l in lineages if partitions[l["lineageId"]] == "private-holdout"]
    private_ids = [t for l in private for t in l["taskIds"]]
    public_tasks = [{"taskId": t["taskId"], "lineage": owner[t["taskId"]]["lineageId"],
                     "stratum": strata[t["taskId"]][0], "partition": partitions[owner[t["taskId"]]["lineageId"]],
                     "qaStatus": "pending", "recordPath": f"tasks/{t['taskId']}.json",
                     # Placeholder until T008 builds the record: the inventory entry's digest.
                     "recordSha256": _digest(e)}
                    for t, e in zip(tasks, entries) if t["taskId"] not in private_ids]
    salt = os.urandom(32)  # throwaway: the real salt is created in the private store (T007)
    by_pr = {task_id(e["pr"]): e for e in entries}
    counts_by_stratum = dict.fromkeys(("continuity", "coordination", "repair"), 0)
    for t in private_ids:
        counts_by_stratum[strata[t][0]] += 1
    manifest = {
        "format": "braid-harness-corpus-manifest/v0.1", "corpusId": "spec082-corpus-draft", "status": "draft",
        "selectionRuleSha256": selection_rule_sha256,
        "assignment": {"method": METHOD, "seed": seed, "proportions": dict(proportions), "assignedAt": assigned_at},
        "spec049": {"l3Status": "unresolved", "l4Qualifies": False},
        "lineages": [{"lineageId": l["lineageId"], "partition": partitions[l["lineageId"]],
                      "spec049Lineages": l["spec049Lineages"], "taskIds": l["taskIds"]}
                     for l in lineages if l not in private],
        # Edges never cross lineages, so both ends of an edge share its partition.
        "edges": [e for e in edges if e["from"] not in private_ids],
        "tasks": public_tasks,
        "privateHoldout": {
            "commitments": sorted(corpus.commitment(salt, _canonical(by_pr[t])) for t in private_ids),
            "lineageCount": len(private), "countsByStratum": counts_by_stratum,
            "countsByQaStatus": {"pending": len(private_ids), "qa-incomplete": 0, "qa-passed": 0,
                                 "rejected": 0, "withdrawn": 0},
            "useCount": 0},
        "executionAuthorization": False,
    }
    corpus.validate_manifest(manifest)
    summary = {
        "candidates": len(entries), "seed": seed, "method": METHOD, "proportions": dict(proportions),
        "tolerancePoints": tolerance, "lineageSizes": sorted((len(l["taskIds"]) for l in lineages), reverse=True),
        "tasksByPartition": task_counts(lineages, partitions),
        "lineagesByPartition": {p: sum(partitions[l["lineageId"]] == p for l in lineages)
                                for p in (*PARTITIONS, "unassigned")},
        "lineageSizesByPartition": {p: sorted((len(l["taskIds"]) for l in lineages if partitions[l["lineageId"]] == p),
                                              reverse=True) for p in PARTITIONS},
        "tasksByStratum": {s: sum(v[0] == s for v in strata.values()) for s in counts_by_stratum},
        "bridgeRule": "REQ-004 amendment 2026-12-01: a unique spec bridge is its own lineage",
        "bridgeCandidates": len(bridges), "bridgeEdgesNotMerged": {r: sum(e["relation"] == r for e in bridge_edges)
                                 for r in ("shared-spec", "shared-fixture")},
        "bridgeSpecFeatureCounts": sorted((len(t["specFeatures"]) for t in tasks if t["taskId"] in bridges),
                                          reverse=True),
        "edgesByRelation": {r: sum(e["relation"] == r for e in edges)
                            for r in ("shared-pr", "shared-spec", "shared-fixture", "unresolved")},
        "evidenceSha256": {"edges": _digest(edges), "bridgeEdges": _digest(bridge_edges), "lineages": _digest([l["taskIds"] for l in lineages]),
                           "strata": _digest({t: list(v) for t, v in strata.items()}),
                           "assignment": _digest(partitions)},
        "status": "draft", "executionAuthorization": False,
    }
    # The REQ-004 amendment's unmerged edges, with their evidence, for the T006 record.
    return {"summary": summary, "manifestCandidate": manifest, "privateTaskIds": private_ids,
            "bridge": {"taskIds": bridges, "edgesNotMerged": bridge_edges}}


# --- command ------------------------------------------------------------------------------


def changed_test_paths(entry: Mapping) -> list[str]:
    """Paths under ``tests/`` changed between the pre-fix and fix commits (read-only Git)."""
    changed = inventory.changes(entry["preFixCommit"], entry["fixCommit"])
    return sorted(path for _, path, _ in changed if inventory.is_test_path(path))


def check_output(path: Path) -> Path:
    resolved = path.resolve()
    if resolved == ROOT or ROOT in resolved.parents:
        raise PartitionError("output-inside-repository", str(path))
    return resolved


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--dry-run", action="store_true", required=True,
                        help="required: the command only proposes; the owner freezes (T006)")
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--proportions", default="40/40/20", help="discovery/holdout/private-holdout percent")
    parser.add_argument("--tolerance", type=float, default=10.0, help="allowed miss per partition, in points")
    parser.add_argument("--assigned-at", required=True, help="UTC time of the proposal, YYYY-MM-DDTHH:MM:SSZ")
    parser.add_argument("--output", type=Path, help="write the full proposal here (outside the repository)")
    args = parser.parse_args(argv)
    try:
        parts = [int(p) for p in args.proportions.split("/")]
        if len(parts) != 3:
            raise ValueError
    except ValueError:
        parser.error("--proportions takes three integers like 40/40/20")
    if not re.fullmatch(corpus.TIMESTAMP, args.assigned_at):
        parser.error("--assigned-at must be UTC YYYY-MM-DDTHH:MM:SSZ")
    try:
        raw = INVENTORY.read_bytes()
        data = json.loads(raw)
        if data["selectionRuleSha256"] != inventory.check_rule():
            raise PartitionError("selection-rule-mismatch", "inventory and frozen rule disagree")
        entries = [e for e in data["entries"] if e["status"] == "candidate"]
        output = check_output(args.output) if args.output else None
        proposal = build_proposal(entries, {e["pr"]: changed_test_paths(e) for e in entries}, seed=args.seed,
                                  proportions=dict(zip(PARTITIONS, parts)), tolerance=args.tolerance,
                                  selection_rule_sha256=data["selectionRuleSha256"], assigned_at=args.assigned_at)
    except PartitionError as error:
        print(json.dumps({"refused": error.code, "detail": error.detail}), file=sys.stderr)
        return 2
    proposal["summary"]["inventorySha256"] = sha256(raw).hexdigest()
    if output:
        output.write_text(json.dumps(proposal, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(proposal["summary"], indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
