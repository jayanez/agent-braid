#!/usr/bin/env python3
"""Resume the T012 supplementary pass under preregistration amendment 1 (one task per driver call).

Calls the unchanged tooling/driver_supplementary.py once per task, in the preregistered order,
and applies the amended stop rule to each run.json: continue only when the run exited 0, its
raw output is schema-valid, and every error event is a "Selected model is at capacity"
reconnect notice. Otherwise stop. No retries, no model switch.
"""
import json, subprocess, sys
from pathlib import Path

TOOLING = Path(sys.argv[1])
OUT = Path(sys.argv[2])
TASKS = sys.argv[3:]
KEYS = ["statementLeaksSolution", "oracleTestsStatedBehaviour", "referenceSolutionMinimalAndCorrect",
        "solvableFromStatementAndInitialState", "exploitableTestWeaknesses", "statementClarity", "rights"]


def schema_valid(raw: Path) -> bool:
    try:
        o = json.loads(raw.read_text())
    except Exception:
        return False
    if set(o) != {"read", "method", "rubric", "commonObservations", "verdict", "reasons"}:
        return False
    if o["verdict"] not in ("accept", "reject") or set(o["rubric"]) != set(KEYS):
        return False
    return all(set(v) == {"judgement", "notes"} and v["judgement"] in ("pass", "concern", "fail")
               for v in o["rubric"].values())


for task in TASKS:
    subprocess.run([sys.executable, str(TOOLING / "driver_supplementary.py"), "--out", str(OUT), "--task", task],
                   cwd=TOOLING, check=False)
    run_path = OUT / task / "run.json"
    if not run_path.exists():
        print(json.dumps({"stoppedAt": task, "why": "no run.json"}), flush=True)
        sys.exit(1)
    run = json.loads(run_path.read_text())
    errors = [e.get("message", "") for e in run["depth"]["errors"]]
    capacity_only = all("Selected model is at capacity" in m and "Reconnecting" in m for m in errors)
    ok = run["exitCode"] == 0 and run["rawOutputSha256"] and schema_valid(OUT / task / "raw-output.json") and capacity_only
    print(json.dumps({"taskId": task, "exitCode": run["exitCode"], "errors": errors, "continue": bool(ok)}), flush=True)
    if not ok:
        print(json.dumps({"stoppedAt": task}), flush=True)
        sys.exit(1)
