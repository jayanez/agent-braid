# SPDX-License-Identifier: AGPL-3.0-only
"""The SHA-256 that each file pinned by SPEC-065 must have today.

The withdrawn qualification fixed twelve files (``t016.json``, the launcher record of 2026-12-22 and ``UNHASHED``). A
later change of one of them needs a record in ``evidence/post-withdrawal/``, with the hash before and after it. The
records form one chain: a gap, a repeated number or a wrong "before" is an error, so no change passes without its own.
A record can add a file that the environment hash covers from then on (``environmentInputsAdded``); the chain follows it too.
"""
import json
from pathlib import Path

from agent_braid import harness_hosts_native

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "specs" / "065-native-claude-containment" / "evidence"
POST_WITHDRAWAL = EVIDENCE / "post-withdrawal"
RECORD_VERSION = "spec065-post-withdrawal-v1"


def qualified_hashes() -> dict[str, str]:
    """``{path: sha256}`` of the twelve files while the qualification of 2026-12-15 was in force. History: never edited."""
    fixes = json.loads((ROOT / "specs" / "082-harness-task-qa-infra-controls" / "evidence" /
                        "reference-fixes-20261222.json").read_text())["file"]
    unhashed = {f"agent_braid/{name}": value for name, value in harness_hosts_native.UNHASHED.items()}
    return json.loads((EVIDENCE / "t016.json").read_text())["inputs"] | {fixes["path"]: fixes["sha256After"]} | unhashed


def follow(records: list[dict], hashes: dict[str, str]) -> dict[str, str]:
    """``hashes`` after ``records``, in the order of their ``sequence``."""
    current = dict(hashes)
    for number, record in enumerate(sorted(records, key=lambda r: r["sequence"]), 1):
        if (record["recordVersion"], record["sequence"]) != (RECORD_VERSION, number):
            raise ValueError(f"record {number} is missing, repeated or of another version")
        if (record["executionAuthorization"], record["qualification"]) != (False, "none"):
            raise ValueError(f"record {number} claims an authorization or a qualification")
        for path, change in record["files"].items():
            if current.get(path) != change["sha256Before"] or change["sha256After"] == change["sha256Before"]:
                raise ValueError(f"record {number} does not follow the one before it: {path}")
            current[path] = change["sha256After"]
        for path, added in record.get("environmentInputsAdded", {}).items():
            if path in current:
                raise ValueError(f"record {number} adds a file that the chain follows already: {path}")
            current[path] = added
    return current


def post_withdrawal_records() -> list[dict]:
    return [json.loads(path.read_text()) for path in sorted(POST_WITHDRAWAL.glob("*.json"))]


def current_hashes() -> dict[str, str]:
    return follow(post_withdrawal_records(), qualified_hashes())
