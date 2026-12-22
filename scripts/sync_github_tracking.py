#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
"""Audit and explicitly reconcile Spec Kit IDs with GitHub tracking issues.

The repository records are authoritative. This script deliberately does not
infer founder approval, delete issues, or mutate the private Project directly.
"""

from __future__ import annotations

import argparse
from datetime import date
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import subprocess
import sys
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "docs/development/github-tracking.json"
TASK_LINE = re.compile(r"^- \[([ x])\] (T\d{3})(?: \(([^)]+)\))?: (.*)$")
MARKER = re.compile(r"<!-- agent-braid-(?:spec|task)-id: ([^ ]+) -->")
TRACE_FALLBACK = "- Trace: See the parent issue and assurance record."
LEGACY_TRACE_FALLBACK = "- Trace: No direct REQ/SC reference in tasks.md; see the parent issue and assurance record."


def task_cancellations(root: Path, config: dict) -> dict:
    """Validate committed disposition records; bytes do not authenticate an owner."""
    records = {}
    entries = config.get("task_cancellations", {})
    if not isinstance(entries, dict):
        raise ValueError("task cancellations must be a mapping")
    for key, binding in entries.items():
        if not isinstance(key, str) or not re.fullmatch(r"SPEC-\d{3}/T\d{3}", key) or not isinstance(binding, dict) or set(binding) != {"decision", "sha256"}:
            raise ValueError("invalid cancellation binding")
        if not isinstance(binding["decision"], str) or not isinstance(binding["sha256"], str) or not re.fullmatch(r"[0-9a-f]{64}", binding["sha256"]):
            raise ValueError("invalid cancellation path/hash")
        relative = Path(binding["decision"])
        if relative.is_absolute() or ".." in relative.parts or not relative.parts:
            raise ValueError("cancellation decision must be repository relative")
        path = root.resolve()
        for component in relative.parts:
            path = path / component
            if path.is_symlink():
                raise ValueError("symlinked cancellation decision")
        if not path.is_file() or not 0 < path.stat().st_size <= 16384:
            raise ValueError("missing or oversized cancellation decision")
        raw = path.read_bytes()
        if hashlib.sha256(raw).hexdigest() != binding["sha256"]:
            raise ValueError("cancellation decision hash drift")
        record = json.loads(raw)
        expected = {"version": "agent-braid-task-cancellation-v1", "taskId": key,
                    "decision": "adopted", "disposition": "cancelled-partial-infeasible",
                    "stateReason": "not_planned"}
        if not isinstance(record, dict) or any(record.get(k) != v for k, v in expected.items()) or record.get("criterionCompleted") is not False:
            raise ValueError("cancellation requires explicit adopted noncompletion")
        if any(not isinstance(record.get(k), str) or not record[k].strip() for k in ("reason", "sourceReference")):
            raise ValueError("cancellation needs reason and owner provenance")
        if not isinstance(record.get("taskLineSha256"), str) or not re.fullmatch(r"[0-9a-f]{64}", record["taskLineSha256"]):
            raise ValueError("cancellation requires original criterion binding")
        if "criterionSha256" in record and (not isinstance(record["criterionSha256"], str) or not re.fullmatch(r"[0-9a-f]{64}", record["criterionSha256"])):
            raise ValueError("invalid full-criterion binding")
        records[key] = record
    return records


def validate_milestone_numbers(config: dict) -> dict:
    numbers = config.get("milestone_numbers", {})
    if not isinstance(numbers, dict) or not set(numbers) <= set(config["milestones"]):
        raise ValueError("milestone numbers must name declared milestones")
    if any(type(number) is not int or number <= 0 for number in numbers.values()):
        raise ValueError("milestone numbers must be positive integers")
    if len(set(numbers.values())) != len(numbers):
        raise ValueError("duplicate configured milestone number")
    return numbers


def validate_unpublished_milestones(config: dict) -> list[str]:
    """Milestones deliberately kept off GitHub; the full audit reports but does not fail on them."""
    names = config.get("unpublished_milestones", [])
    if not isinstance(names, list) or any(not isinstance(name, str) for name in names):
        raise ValueError("unpublished milestones must be a list of milestone names")
    if len(set(names)) != len(names):
        raise ValueError("duplicate unpublished milestone entry")
    unknown = sorted(set(names) - set(config["milestones"]))
    if unknown:
        raise ValueError(f"unpublished milestone is not declared: {unknown}")
    numbered = sorted(set(names) & set(config.get("milestone_numbers", {})))
    if numbered:
        raise ValueError(f"unpublished milestone has a registered GitHub number: {numbered}")
    return names


PARKED_MILESTONE = "Deferred"
PARKED_REVIEW_WARN_DAYS = 30
ISO_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")


def markdown_anchors(text: str) -> set[str]:
    """Reuse the repository link checker's heading-anchor rules (loaded by path: scripts/ is not a package)."""
    spec = importlib.util.spec_from_file_location("validate_repository", ROOT / "scripts/validate_repository.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.markdown_anchors(text)


def validate_parked_reviews(root: Path, config: dict, desired: list[dict]) -> dict:
    """Dated review reminders for parked work: key -> {review_by, source}.

    Each key names an open tracked record. Closing it makes this refuse, which is the
    prompt to remove the entry (see GITHUB_TRACKING.md, "Parked-work review dates").
    """
    entries = config.get("parked_reviews", {})
    if not isinstance(entries, dict):
        raise ValueError("parked reviews must be a mapping")
    open_keys = {item["key"] for item in desired if item["state"] == "open"}
    for key, entry in entries.items():
        if key not in open_keys:
            raise ValueError(f"parked review {key!r} must name an open tracked record; remove the entry once it closes")
        if not isinstance(entry, dict) or set(entry) != {"review_by", "source"}:
            raise ValueError(f"parked review {key} needs exactly review_by and source")
        review_by, source = entry["review_by"], entry["source"]
        if not isinstance(review_by, str) or not ISO_DATE.fullmatch(review_by):
            raise ValueError(f"parked review {key} review_by must be YYYY-MM-DD")
        try:
            date.fromisoformat(review_by)
        except ValueError as exc:
            raise ValueError(f"parked review {key} review_by is not a calendar date") from exc
        if not isinstance(source, str) or not source:
            raise ValueError(f"parked review {key} needs a source")
        name, _, fragment = source.partition("#")
        relative = Path(name)
        if relative.is_absolute() or ".." in relative.parts or not (root / relative).is_file():
            raise ValueError(f"parked review {key} source must be an existing repository file")
        if fragment and (relative.suffix != ".md" or fragment not in markdown_anchors(
                (root / relative).read_text(encoding="utf-8"))):
            raise ValueError(f"parked review {key} source anchor does not resolve: #{fragment}")
    return entries


def parked_review_warnings(config: dict, milestones: dict, today: date) -> list[str]:
    """GitHub ``::warning::`` lines for the audit; informational, never a failure.

    No entries means no-op. With entries, one warning per review date that is within
    30 days or past, and one retirement warning once the Deferred milestone has no
    open issue left.
    """
    entries = config.get("parked_reviews", {})
    if not entries:
        return []
    warnings = []
    for key, entry in sorted(entries.items(), key=lambda pair: (pair[1]["review_by"], pair[0])):
        days = (date.fromisoformat(entry["review_by"]) - today).days
        if days > PARKED_REVIEW_WARN_DAYS:
            continue
        when = (f"is due in {days} day{'s' if days != 1 else ''}" if days >= 0
                else f"was due {-days} day{'s' if days != -1 else ''} ago")
        warnings.append(f"::warning title=Parked work review::{key} review by {entry['review_by']} {when}; "
                        f"decide or move the date ({entry['source']})")
    deferred = resolve_milestones(config, milestones).get(PARKED_MILESTONE)
    if deferred is not None and deferred.get("open_issues") == 0:
        warnings.append("::warning title=Deferred is empty::Deferred is empty: close the milestone, remove the "
                        "STATUS parked table and parked_reviews, and remove this step.")
    return warnings


def partition_unpublished(config: dict, desired: list[dict],
                          operations: list[dict]) -> tuple[list[dict], dict]:
    """Split full-audit operations into counted ones and those of listed unpublished milestones.

    Only operations that can be attributed to a listed milestone (its creation, or a
    source record whose desired milestone is listed) are set aside; everything else,
    including orphan reviews, still counts.
    """
    listed = set(validate_unpublished_milestones(config))
    if not listed:
        return operations, {}
    milestone_of = {item["key"]: item["milestone"] for item in desired}
    counted: list[dict] = []
    skipped: dict[str, dict] = {}
    for operation in operations:
        if "key" in operation:
            owner = milestone_of.get(operation["key"])
        else:
            owner = operation.get("name")
        if owner in listed:
            entry = skipped.setdefault(owner, {"pending": 0, "operations": []})
            entry["pending"] += 1
            entry["operations"].append(operation)
        else:
            counted.append(operation)
    return counted, {name: skipped[name] for name in config["unpublished_milestones"] if name in skipped}


def resolve_milestones(config: dict, milestones: dict) -> dict:
    numbers = validate_milestone_numbers(config)
    by_number = {item["number"]: item for item in milestones.values()}
    if len(by_number) != len(milestones):
        raise ValueError("duplicate remote milestone number")
    resolved = {}
    for name in config["milestones"]:
        if name in numbers:
            number = numbers[name]
            if number not in by_number:
                raise ValueError(f"registered milestone #{number} is missing; never recreate it")
            milestone = by_number[number]
            if name in milestones and milestones[name]["number"] != number:
                raise ValueError(f"milestone title collision: {name!r}")
        else:
            milestone = milestones.get(name)
        if milestone is not None:
            resolved[name] = milestone
    if len({item["number"] for item in resolved.values()}) != len(resolved):
        raise ValueError("multiple configured names resolve to one milestone")
    return resolved


def source_inventory(root: Path = ROOT, config_path: Path = CONFIG) -> tuple[dict, list[dict]]:
    config = json.loads(config_path.read_text(encoding="utf-8"))
    validate_milestone_numbers(config)
    validate_unpublished_milestones(config)
    cancellations = task_cancellations(root, config)
    folders = sorted(path for path in (root / "specs").glob("[0-9]*") if (path / "spec.md").is_file())
    configured = set(config["specs"])
    actual = {path.name for path in folders}
    if configured != actual:
        raise ValueError(f"spec mapping mismatch: missing={sorted(actual-configured)}, stale={sorted(configured-actual)}")
    if any(item["milestone"] not in config["milestones"] for item in config["specs"].values()):
        raise ValueError("a spec names an undeclared milestone")
    if not set(config["closed_milestones"]) <= set(config["milestones"]):
        raise ValueError("a closed milestone is undeclared")
    milestone_overrides = config.get("task_milestone_overrides", {})
    for key, name in milestone_overrides.items():
        if name not in config["milestones"]:
            raise ValueError(f"task milestone override {key} names an unregistered milestone: {name!r}")
    base = f"https://github.com/{config['repository']}/blob/develop/"
    desired: list[dict] = []
    task_keys: set[str] = set()
    for folder in folders:
        spec_id = f"SPEC-{folder.name[:3]}"
        if not re.fullmatch(r"SPEC-\d{3}", spec_id):
            raise ValueError(f"invalid spec directory: {folder.name}")
        spec_text = (folder / "spec.md").read_text(encoding="utf-8")
        first = spec_text.splitlines()[0]
        if not first.startswith("# "):
            raise ValueError(f"missing spec title: {folder}")
        metadata = config["specs"][folder.name]
        if metadata["state"] not in {"open", "closed"}:
            raise ValueError(f"invalid parent state: {folder.name}")
        reason = metadata.get("state_reason")
        if reason is not None and (metadata["state"] != "closed" or reason not in {"completed", "not_planned"}):
            raise ValueError(f"invalid parent state reason: {folder.name}")
        assurance = json.loads((folder / "assurance.json").read_text(encoding="utf-8"))
        reqs = ", ".join(req["id"] for req in assurance["requirements"])
        common = f"[spec.md]({base}specs/{folder.name}/spec.md) · [tasks.md]({base}specs/{folder.name}/tasks.md) · [assurance.json]({base}specs/{folder.name}/assurance.json)"
        desired.append({
            "key": spec_id, "kind": "spec", "parent": None,
            "title": f"[{spec_id}] {first[2:].strip()}",
            "body": f"<!-- agent-braid-spec-id: {spec_id} -->\n\nSource: {common}\n\nRequirements: {reqs}.\n\nIssue state is a bounded tracking record, not a scientific or founder approval.\n",
            "milestone": metadata["milestone"], "state": metadata["state"],
            **({"state_reason": reason} if reason else {}),
        })
        lines = (folder / "tasks.md").read_text(encoding="utf-8").splitlines()
        task_ids: set[str] = set()
        for index, line in enumerate(lines):
            match = TASK_LINE.match(line)
            if not match:
                if re.match(r"^- \[[ x]\] T\d+", line):
                    raise ValueError(f"unparseable task in {folder.name}: {line}")
                continue
            checked, task_id, refs, start = match.groups()
            if task_id in task_ids:
                raise ValueError(f"duplicate task {spec_id}/{task_id}")
            task_ids.add(task_id)
            continuation = []
            block = [line]
            for following in lines[index + 1:]:
                if not following.strip() or following.startswith("- [") or following.startswith("## "):
                    break
                if not following.startswith("  "):
                    break
                continuation.append(following.strip())
                block.append(following)
            task_text = " ".join([start] + continuation)
            key = f"{spec_id}/{task_id}"
            task_keys.add(key)
            if milestone_overrides.get(key) == metadata["milestone"]:
                raise ValueError(f"task milestone override {key} equals its spec milestone; remove it")
            cancellation = cancellations.get(key)
            if cancellation and (checked == "x" or key in config["task_state_overrides"]):
                raise ValueError(f"cancellation cannot overlap completed task: {key}")
            if cancellation and hashlib.sha256(line.encode()).hexdigest() != cancellation["taskLineSha256"]:
                raise ValueError(f"cancelled criterion changed: {key}")
            if cancellation and "criterionSha256" in cancellation and hashlib.sha256("\n".join(block).encode()).hexdigest() != cancellation["criterionSha256"]:
                raise ValueError(f"cancelled criterion changed: {key}")
            if checked == "x" and key in config["task_state_overrides"]:
                raise ValueError(f"remove now-redundant state override: {key}")
            closed = checked == "x" or key in config["task_state_overrides"] or cancellation is not None
            short = re.sub(r"[`\n]+", "", task_text).strip().rstrip(".")
            if len(short) > 105:
                short = short[:102].rstrip() + "..."
            note = config["task_state_overrides"].get(key, "Source checkbox in tasks.md.")
            if cancellation:
                binding = config["task_cancellations"][key]
                note = (f"Owner-adopted cancelled-partial/infeasible (not completed): "
                        f"[decision]({base}{binding['decision']}) (SHA-256 {binding['sha256']}). "
                        f"{cancellation['reason']}")
            desired.append({
                "key": key, "kind": "task", "parent": spec_id,
                "title": f"[{spec_id} {task_id}] {short}",
                "body": f"<!-- agent-braid-task-id: {key} -->\n\n## Task\n\n{task_text}\n\n- Source: {common}\n- Trace: {refs or 'See the parent issue and assurance record.'}\n- State basis: {note}\n\nPlanned and obtained evidence are separate in assurance.json. Closing this issue does not imply human review or scientific proof.\n",
                "milestone": milestone_overrides.get(key, metadata["milestone"]),
                "state": "closed" if closed else "open",
                "task_text": task_text,
                **({"state_reason": "not_planned"} if cancellation else {}),
            })
        if not task_ids:
            raise ValueError(f"no tasks found in {folder.name}")
    unknown_overrides = set(config["task_state_overrides"]) - task_keys
    if unknown_overrides:
        raise ValueError(f"unknown task overrides: {sorted(unknown_overrides)}")
    unknown_milestone_overrides = set(milestone_overrides) - task_keys
    if unknown_milestone_overrides:
        raise ValueError(f"task milestone override names unknown tasks: {sorted(unknown_milestone_overrides)}")
    if set(cancellations) - task_keys:
        raise ValueError("unknown cancelled task")
    if any(not reason.strip() for reason in config["task_state_overrides"].values()):
        raise ValueError("task state overrides need a recorded reason")
    by_key = {item["key"]: item for item in desired}
    pending = set(config["project_review_pending"])
    if len(pending) != len(config["project_review_pending"]) or any(
        key not in by_key or by_key[key]["state"] != "open" for key in pending
    ):
        raise ValueError("Project Review pending must name unique open tracked issues")
    validate_parked_reviews(root, config, desired)
    return config, desired


def gh_api(path: str, *, method: str = "GET", body: dict | None = None) -> Any:
    command = ["gh", "api", path]
    if method != "GET":
        command.extend(["-X", method])
    if body is not None:
        command.extend(["--input", "-"])
    result = subprocess.run(command, input=json.dumps(body) if body is not None else None,
                            text=True, capture_output=True, check=False)
    if result.returncode:
        raise RuntimeError(f"GitHub {method} {path}: {result.stderr.strip()}")
    return json.loads(result.stdout) if result.stdout.strip() else {}


def pages(path: str) -> list[dict]:
    # GitHub lists newest first: a record created while paging (a new pull
    # request, say) pushes the previous page's last item onto the next page.
    # Keep one entry per id so that repeat is not read as a duplicate record.
    items: dict[int, dict] = {}
    page = 1
    while True:
        separator = "&" if "?" in path else "?"
        batch = gh_api(f"{path}{separator}per_page=100&page={page}")
        for item in batch:
            items[item["id"]] = item
        if len(batch) < 100:
            return list(items.values())
        page += 1


def remote_inventory(repo: str, *, milestone_titles_only: bool = False) -> tuple[dict, dict, dict]:
    records = pages(f"repos/{repo}/milestones?state=all")
    milestones = {m["title"]: m for m in records}
    if len(milestones) != len(records):
        raise ValueError("duplicate remote milestone title")
    if milestone_titles_only:
        return milestones, {}, {}
    issues: dict[str, dict] = {}
    title_without_marker: set[str] = set()
    for issue in pages(f"repos/{repo}/issues?state=all"):
        if "pull_request" in issue:
            continue
        match = MARKER.search(issue.get("body") or "")
        if match:
            key = match.group(1)
            if key in issues:
                raise ValueError(f"duplicate GitHub marker {key}: #{issues[key]['number']} and #{issue['number']}")
            issues[key] = issue
        else:
            title_without_marker.add(issue["title"])
    children: dict[str, set[int]] = {}
    for key, issue in issues.items():
        if re.fullmatch(r"SPEC-\d{3}", key):
            children[key] = {item["id"] for item in pages(f"repos/{repo}/issues/{issue['number']}/sub_issues")}
    return milestones, issues, {"children": children, "unmarked_titles": title_without_marker}


def build_plan(config: dict, desired: list[dict], milestones: dict,
               issues: dict, extra: dict, *, milestone_titles_only: bool = False) -> list[dict]:
    operations: list[dict] = []
    numbers = validate_milestone_numbers(config)
    if milestone_titles_only and set(numbers) != set(config["milestones"]):
        raise ValueError("title-only reconciliation requires a number for every milestone")
    resolved = resolve_milestones(config, milestones)
    for name in config["milestones"]:
        milestone = resolved.get(name)
        if milestone is None:
            operations.append({"action": "create_milestone", "name": name})
            continue
        if milestone.get("title", name) != name:
            operations.append({"action": "rename_milestone", "number": milestone["number"],
                               "from": milestone["title"], "to": name})
        if not milestone_titles_only and milestone["state"] != ("closed" if name in config["closed_milestones"] else "open"):
            operations.append({"action": "set_milestone_state", "name": name,
                               "from": milestone["state"],
                               "to": "closed" if name in config["closed_milestones"] else "open"})
    if milestone_titles_only:
        return operations
    desired_keys = {item["key"] for item in desired}
    for key in sorted(set(issues) - desired_keys):
        operations.append({"action": "review_orphan", "key": key, "issue": issues[key]["number"]})
    for item in desired:
        key = item["key"]
        issue = issues.get(key)
        if issue is None:
            if item["title"] in extra["unmarked_titles"]:
                raise ValueError(f"unmarked issue has desired title {item['title']!r}; review before creating")
            operations.append({"action": "create_issue", "key": key})
        else:
            if issue["title"] != item["title"]:
                operations.append({"action": "update_title", "key": key, "from": issue["title"], "to": item["title"]})
            actual = issue.get("milestone") or {}
            actual_milestone = actual.get("title")
            matches = (actual.get("number") == numbers[item["milestone"]]
                       if item["milestone"] in numbers else actual_milestone == item["milestone"])
            if not matches:
                operations.append({"action": "update_milestone", "key": key, "from": actual_milestone, "to": item["milestone"]})
            reason = item.get("state_reason", "completed")
            reason_changed = item["state"] == "closed" and (
                "state_reason" in item or issue.get("state_reason") is not None
            ) and issue.get("state_reason") != reason
            if issue["state"] != item["state"] or reason_changed:
                operation = {"action": "set_state", "key": key, "from": issue["state"], "to": item["state"]}
                if item["state"] == "closed" and ("state_reason" in item or reason_changed):
                    operation["state_reason"] = reason
                    if issue["state"] == "closed" and reason_changed:
                        operation["state_reason_from"] = issue.get("state_reason")
                operations.append(operation)
            if item["kind"] == "task":
                body = issue.get("body") or ""
                if item.get("state_reason") == "not_planned":
                    actual_basis = re.findall(r"^- State basis: .*$", body, re.M)
                    expected_basis = re.search(r"^- State basis: .*$", item["body"], re.M).group()
                    if len(actual_basis) != 1:
                        operations.append({"action": "review_body", "key": key})
                    elif actual_basis[0] != expected_basis:
                        operations.append({"action": "update_state_basis", "key": key,
                                           "from": actual_basis[0], "to": expected_basis})
                task_match = re.search(r"## Task\n\n(.*?)\n\n- Source:", body, re.S)
                expected_trace = re.search(r"^- Trace: .*$", item.get("body", ""), re.M)
                actual_traces = re.findall(r"^- Trace: .*$", body, re.M)
                trace_changed = expected_trace and actual_traces != [expected_trace.group()] and not (
                    expected_trace.group() == TRACE_FALLBACK and actual_traces == [LEGACY_TRACE_FALLBACK]
                )
                if not task_match or (expected_trace and len(actual_traces) != 1):
                    operations.append({"action": "review_body", "key": key})
                elif task_match.group(1) != item["task_text"] or trace_changed:
                    operation = {"action": "update_task_text", "key": key}
                    if trace_changed:
                        operation.update(trace_from=actual_traces[0], trace_to=expected_trace.group())
                    operations.append(operation)
        if item["parent"]:
            parent_known = item["parent"] in issues or item["parent"] in extra.get("external_parents", ())
            if not parent_known or issue is None or issue["id"] not in extra["children"].get(item["parent"], set()):
                operations.append({"action": "link_subissue", "key": key, "parent": item["parent"]})
        if issue is None and item["state"] == "closed":
            operations.append({"action": "set_state", "key": key, "from": "open", "to": "closed",
                               **({"state_reason": item["state_reason"]} if "state_reason" in item else {})})
    return operations


def milestone_plan(config: dict, desired: list[dict], milestones: dict,
                  issues: dict, extra: dict, milestone_number: int,
                  new_record_keys: set[str] | None = None) -> tuple[dict, list[dict], dict, list[dict]]:
    """Build a fail-closed plan for one registered milestone and its managed issues."""
    names = [name for name, number in validate_milestone_numbers(config).items()
             if number == milestone_number]
    if len(names) != 1:
        raise ValueError(f"milestone number #{milestone_number} is not uniquely registered")
    name = names[0]
    selected = [item for item in desired if item["milestone"] == name]
    selected_keys = {item["key"] for item in selected}
    new_record_keys = new_record_keys or set()
    desired_by_key = {item["key"]: item for item in desired}
    if not selected:
        raise ValueError(f"milestone #{milestone_number} has no configured source records")
    for key in sorted(new_record_keys):
        if key not in desired_by_key:
            raise ValueError(f"new-record allowlist contains unknown source record: {key}")
        if key not in selected_keys:
            raise ValueError(f"new-record allowlist contains a record outside milestone #{milestone_number}: {key}")
        if key in issues:
            raise ValueError(f"new-record allowlist entry already exists remotely: {key}")

    # The remote inventory is intentionally complete. Check every issue currently
    # assigned here before narrowing, so a moved/deleted/unknown managed ID cannot
    # disappear behind the selected source filter.
    for key, issue in issues.items():
        actual = issue.get("milestone") or {}
        if actual.get("number") == milestone_number and key not in selected_keys:
            raise ValueError(f"unknown or out-of-scope managed issue #{issue['number']} is assigned to milestone #{milestone_number}: {key}")
    for item in selected:
        issue = issues.get(item["key"])
        if issue is None:
            if item["key"] not in new_record_keys:
                raise ValueError(f"managed issue is missing for selected source record {item['key']}")
            continue
        actual = issue.get("milestone") or {}
        if actual.get("number") != milestone_number:
            raise ValueError(f"selected issue {item['key']} moved from registered milestone #{milestone_number}")

    scoped_config = {
        **config,
        "milestones": {name: config["milestones"][name]},
        "closed_milestones": [name] if name in config["closed_milestones"] else [],
        "milestone_numbers": {name: milestone_number},
    }
    scoped_desired = selected
    scoped_issues = {key: issues[key] for key in selected_keys if key in issues}
    # A task overridden into this milestone keeps its parent in another one: that
    # parent is outside the scope but must exist remotely for the link check.
    external_parents = {item["parent"] for item in selected
                        if item["parent"] and item["parent"] not in selected_keys}
    unpublished = sorted(external_parents - set(issues))
    if unpublished:
        raise ValueError(f"parent {unpublished[0]} of a task in milestone #{milestone_number} is not published; "
                         "publish its own milestone first")
    scoped_extra = {
        "children": {key: value for key, value in extra.get("children", {}).items()
                     if key in selected_keys or key in external_parents},
        "external_parents": external_parents,
        "unmarked_titles": extra.get("unmarked_titles", set()),
    }
    scoped_milestones = {title: milestone for title, milestone in milestones.items()
                         if milestone.get("number") == milestone_number}
    operations = build_plan(scoped_config, scoped_desired, scoped_milestones,
                            scoped_issues, scoped_extra)
    return scoped_config, scoped_desired, scoped_issues, operations


def apply_plan(repo: str, config: dict, desired: list[dict], milestones: dict,
               issues: dict, operations: list[dict]) -> None:
    by_key = {item["key"]: item for item in desired}
    milestones = resolve_milestones(config, milestones)
    for operation in operations:
        action = operation["action"]
        if action.startswith("review_"):
            raise ValueError(f"manual review required before apply: {operation}")
        if action == "set_state":
            item = by_key[operation["key"]]
            if operation["to"] != item["state"] or operation.get("state_reason", item.get("state_reason", "completed")) != item.get("state_reason", "completed"):
                raise ValueError("reviewed closure reason drift")
        if action == "update_state_basis":
            item = by_key[operation["key"]]
            actual = re.findall(r"^- State basis: .*$", issues[item["key"]].get("body", ""), re.M)
            expected = re.findall(r"^- State basis: .*$", item["body"], re.M)
            if item.get("state_reason") != "not_planned" or actual != [operation["from"]] or expected != [operation["to"]]:
                raise ValueError("reviewed state basis drift")
    for operation in operations:
        action = operation["action"]
        if action == "rename_milestone":
            milestones[operation["to"]] = gh_api(
                f"repos/{repo}/milestones/{operation['number']}", method="PATCH",
                body={"title": operation["to"]})
        elif action == "create_milestone":
            name = operation["name"]
            milestones[name] = gh_api(f"repos/{repo}/milestones", method="POST",
                                      body={"title": name, "description": config["milestones"][name],
                                            "state": "closed" if name in config["closed_milestones"] else "open"})
        elif action == "set_milestone_state":
            name = operation["name"]
            milestone = milestones[name]
            milestones[name] = gh_api(f"repos/{repo}/milestones/{milestone['number']}", method="PATCH",
                                      body={"state": operation["to"]})
        elif action == "create_issue":
            item = by_key[operation["key"]]
            issue = gh_api(f"repos/{repo}/issues", method="POST", body={
                "title": item["title"], "body": item["body"],
                "milestone": milestones[item["milestone"]]["number"],
                "labels": [item["kind"]],
            })
            issues[item["key"]] = issue
        elif action in {"update_title", "update_milestone", "set_state", "update_task_text", "update_state_basis"}:
            key = operation["key"]
            issue = issues[key]
            item = by_key[key]
            if action == "update_title":
                payload = {"title": item["title"]}
            elif action == "update_milestone":
                payload = {"milestone": milestones[item["milestone"]]["number"]}
            elif action == "set_state":
                payload = {"state": item["state"]}
                if item["state"] == "closed":
                    payload["state_reason"] = item.get("state_reason", "completed")
            elif action == "update_state_basis":
                payload = {"body": re.sub(r"^- State basis: .*$", lambda m: operation["to"],
                                         issue["body"], count=1, flags=re.M)}
            else:
                original = issue["body"]
                updated = re.sub(r"(## Task\n\n).*?(\n\n- Source:)",
                                 lambda m: m.group(1) + item["task_text"] + m.group(2), original, count=1, flags=re.S)
                if "trace_to" in operation:
                    expected_trace = re.search(r"^- Trace: .*$", item["body"], re.M)
                    if not expected_trace or expected_trace.group() != operation["trace_to"] \
                            or re.findall(r"^- Trace: .*$", original, re.M) != [operation["trace_from"]]:
                        raise ValueError(f"reviewed task trace changed before apply: {key}")
                    updated = re.sub(r"^- Trace: .*$", lambda m: operation["trace_to"],
                                     updated, count=1, flags=re.M)
                payload = {"body": updated}
            issues[key] = gh_api(f"repos/{repo}/issues/{issue['number']}", method="PATCH", body=payload)
        elif action == "link_subissue":
            parent = issues[operation["parent"]]
            child = issues[operation["key"]]
            gh_api(f"repos/{repo}/issues/{parent['number']}/sub_issues", method="POST",
                   body={"sub_issue_id": child["id"]})
        print(f"applied {action}: {operation.get('key', operation.get('name', operation.get('to')))}", flush=True)


def main(argv: list[str] | None = None, today: date | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["source", "audit", "apply"])
    parser.add_argument("--confirm-repository", help="Required exact owner/repo for remote writes")
    parser.add_argument("--plan-sha256", help="Digest from a reviewed audit; required for apply")
    parser.add_argument("--milestone-titles-only", action="store_true",
                        help="Audit/apply only registered milestone titles; never write issues or states")
    parser.add_argument("--milestone-number", type=int,
                        help="Audit/apply only source records assigned to this registered milestone number")
    parser.add_argument("--new-record-key", action="append", default=[], metavar="ID",
                        help="Explicitly authorize creation of this missing managed ID within --milestone-number (repeatable)")
    args = parser.parse_args(argv)
    if args.mode == "source" and (args.milestone_titles_only or args.milestone_number is not None):
        parser.error("milestone scopes are available only for audit/apply")
    if args.milestone_titles_only and args.milestone_number is not None:
        parser.error("--milestone-titles-only and --milestone-number are mutually exclusive")
    if args.new_record_key and args.milestone_number is None:
        parser.error("--new-record-key requires --milestone-number")
    if len(args.new_record_key) != len(set(args.new_record_key)):
        parser.error("--new-record-key entries must be unique")
    if args.milestone_number is not None and args.milestone_number <= 0:
        parser.error("--milestone-number must be a positive integer")
    config, desired = source_inventory()
    if args.mode == "source":
        print(json.dumps({"specs": sum(x["kind"] == "spec" for x in desired),
                          "tasks": sum(x["kind"] == "task" for x in desired),
                          "tasks_completed": sum(x["kind"] == "task" and x["state"] == "closed" and x.get("state_reason") != "not_planned" for x in desired),
                          "tasks_cancelled": sum(x.get("state_reason") == "not_planned" for x in desired),
                          "milestones": len(config["milestones"]),
                          "project_review_pending": len(config["project_review_pending"]),
                          "project_url": config["project_url"]}, indent=2))
        return 0
    repo = config["repository"]
    milestones, issues, extra = remote_inventory(repo, milestone_titles_only=args.milestone_titles_only)
    skipped: dict[str, dict] = {}
    if args.milestone_number is not None:
        scoped_config, scoped_desired, scoped_issues, operations = milestone_plan(
            config, desired, milestones, issues, extra, args.milestone_number,
            set(args.new_record_key))
        scoped_milestones = {title: milestone for title, milestone in milestones.items()
                             if milestone.get("number") == args.milestone_number}
        scope = f"milestone:{args.milestone_number}"
        digest_payload = {"repository": repo, "scope": scope,
                          "milestone_number": args.milestone_number,
                          "new_record_keys": sorted(args.new_record_key), "operations": operations}
    else:
        scoped_config, scoped_desired, scoped_issues, scoped_milestones = config, desired, issues, milestones
        operations = build_plan(config, desired, milestones, issues, extra,
                                milestone_titles_only=args.milestone_titles_only)
        scope = "milestone-titles" if args.milestone_titles_only else "full"
        if scope == "full":
            published = sorted(name for name in validate_unpublished_milestones(config) if name in milestones)
            if published:
                raise ValueError(f"unpublished milestone exists on GitHub: {published}; "
                                 "remove it from unpublished_milestones")
            operations, skipped = partition_unpublished(config, desired, operations)
        digest_payload = {"repository": repo, "scope": scope, "operations": operations,
                          **({"skipped_unpublished": skipped} if skipped else {})}
    plan_digest = hashlib.sha256(json.dumps(digest_payload,
                                            sort_keys=True, ensure_ascii=False,
                                            separators=(",", ":")).encode("utf-8")).hexdigest()
    print(json.dumps({"repository": repo, "project_url": config["project_url"],
                      "scope": scope,
                      **({"milestone_number": args.milestone_number} if args.milestone_number is not None else {}),
                      **({"new_record_keys": sorted(args.new_record_key)} if args.milestone_number is not None else {}),
                      "plan_sha256": plan_digest, "operations": operations,
                      **({"skipped_unpublished": skipped} if skipped else {})},
                     indent=2, ensure_ascii=False))
    for name, entry in skipped.items():
        print(f"tracking sync: skipped unpublished milestone {name!r}: {entry['pending']} pending "
              "operations (listed in unpublished_milestones; not counted)", file=sys.stderr)
    if args.mode == "audit":
        if scope == "full":
            for line in parked_review_warnings(config, milestones, today or date.today()):
                print(line, file=sys.stderr)
        return 1 if operations else 0
    if args.confirm_repository != repo:
        parser.error(f"apply requires --confirm-repository {repo} after reviewing the audit output")
    if args.plan_sha256 != plan_digest:
        parser.error("apply requires --plan-sha256 from the reviewed audit; rerun audit if the plan changed")
    branch = subprocess.run(["git", "branch", "--show-current"], cwd=ROOT, text=True,
                            capture_output=True, check=True).stdout.strip()
    dirty = subprocess.run(["git", "status", "--porcelain"], cwd=ROOT, text=True,
                           capture_output=True, check=True).stdout.strip()
    if branch != "develop" or dirty:
        parser.error("apply requires a clean develop checkout containing the reviewed source records")
    apply_plan(repo, scoped_config, scoped_desired, scoped_milestones, scoped_issues, operations)
    if args.milestone_titles_only:
        print("Registered milestone titles reconciled; issue and milestone states were outside this scope.")
    elif args.milestone_number is not None:
        print(f"Registered milestone #{args.milestone_number} reconciled within its reviewed scope.")
    else:
        print("Repository issues and milestones reconciled. Verify private Project membership and Review pending status in the Project UI.")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, RuntimeError) as exc:
        print(f"tracking sync: {exc}", file=sys.stderr)
        sys.exit(2)
