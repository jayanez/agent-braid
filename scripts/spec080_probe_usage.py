# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-080 T021: usage counters of the Codex streams in the private T010 probe lab directory.

``extract`` prints, for every Codex stream there, the ``usage`` object of each ``turn.completed`` row, the model id, the
Codex version, the date and the SHA-256 of the file. It prints no other content and no path: a value that is not a
counter, a model id or a version is replaced by a fixed word. It writes nothing and follows no symbolic link.
``price`` reads that output (or the evidence record) and prices each turn with the driver's ``codex_cost``.

    python -m scripts.spec080_probe_usage extract > usage.json
    python -m scripts.spec080_probe_usage price usage.json --cache-write 2.50
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from scripts.spec080_cycle2 import USAGE_KEYS, codex_cost

LAB = Path.home() / ".agent-braid-lab/spec080-t010"  # make_probe_lab in scripts/spec080_t010_run.sh
MODEL = re.compile(r"gpt-[0-9]+(?:\.[0-9]+)*(?:-[a-z]{1,12})?")
VERSION = re.compile(r"[0-9]+\.[0-9]+\.[0-9]+(?:-(?:alpha|beta|rc)(?:\.[0-9]+)*)?")


def rows(data: bytes) -> tuple[list[dict], int]:
    """The JSON objects of a stream, and the number of non-empty lines that are not one."""
    found, bad = [], 0
    for line in data.splitlines():
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except ValueError:
            row = None
        if isinstance(row, dict):
            found.append(row)
        else:
            bad += 1
    return found, bad


def counters(usage: Any) -> Any:
    """The usage object as it is, or a fixed word if it holds anything other than known integer counters."""
    if usage is None:
        return "missing"
    if not isinstance(usage, dict) or not set(usage) <= USAGE_KEYS or any(type(v) is not int for v in usage.values()):
        return "unexpected-shape"
    return usage


def host_run(run: Path) -> tuple[str, str]:
    """Model id and Codex version from the probe result file of the same run."""
    path = run / "probe" / "heldout-codex-probe.json"
    if path.is_symlink() or not path.is_file():
        return "not-recorded", "not-recorded"
    meta = json.loads(path.read_bytes()).get("hostRun") or {}
    model, version = str(meta.get("model")), str(meta.get("version")).removeprefix("codex-cli ")
    return (model if MODEL.fullmatch(model) else "not-recorded", version if VERSION.fullmatch(version) else "not-recorded")


def extract(lab: Path) -> dict:
    """Every ``.jsonl`` file of every probe run is read; it is a Codex file by its directory or by a turn.completed row."""
    runs = sorted(p for p in lab.iterdir() if p.is_dir() and not p.is_symlink())
    streams, other = [], 0
    for run in runs:
        model, version = host_run(run)
        for path in sorted(run.rglob("*.jsonl")):
            if path.is_symlink() or not path.resolve().is_relative_to(lab.resolve()):
                raise SystemExit("STOP: a stream is a symbolic link or outside the lab directory")
            data = path.read_bytes()
            found, bad = rows(data)
            turns = [r for r in found if r.get("type") == "turn.completed"]
            if "codex" not in path.parent.name and not turns:
                other += 1
                continue
            at = path.stat().st_mtime
            streams.append({
                "kind": "rollout" if path.name.endswith(".rollout.jsonl") else "stream",
                "attempt": "retry" if "-retry" in path.name else "first",
                "dateLocal": datetime.fromtimestamp(at).date().isoformat(),
                "dateUtc": datetime.fromtimestamp(at, timezone.utc).date().isoformat(),
                "model": model, "codexVersion": version, "sha256": hashlib.sha256(data).hexdigest(),
                "unreadableLines": bad, "turnCompletedUsage": [counters(r.get("usage")) for r in turns], "_at": at})
    streams.sort(key=lambda s: (s["kind"] != "stream", s.pop("_at")))
    return {"probeRuns": len(runs), "otherHostStreams": other, "codexFiles": streams}


def price(data: dict, cache_write: float) -> list[dict]:
    prices = {"input": 2.0, "cachedInput": 0.1, "cacheWrite": cache_write, "output": 10.0}
    out = []
    for s in data["codexFiles"]:
        if s["turnCompletedUsage"]:
            stdout = "\n".join(json.dumps({"type": "turn.completed", "usage": u}) for u in s["turnCompletedUsage"])
            cost = codex_cost(stdout, prices)
            out.append({"sha256": s["sha256"], "usd": cost[0] if cost else None})
    return out


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="command", required=True)
    sub.add_parser("extract").add_argument("--lab-dir", type=Path, default=LAB)
    c = sub.add_parser("price")
    c.add_argument("file", type=Path)
    c.add_argument("--cache-write", type=float, choices=(2.5, 5.0), required=True)
    a = p.parse_args()
    result = extract(a.lab_dir) if a.command == "extract" else price(json.loads(a.file.read_text()), a.cache_write)
    print(json.dumps(result, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
