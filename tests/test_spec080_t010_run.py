# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-080 T010 owner command: argument refusals and the frozen run plan (no build, no host, no model)."""

from __future__ import annotations

import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/spec080_t010_run.sh"
PLAN = ROOT / "specs/080-harness-skill-every-host/evidence/t010-run-plan.json"


class OwnerCommandTests(unittest.TestCase):
    def run_script(self, *args: str) -> tuple[subprocess.CompletedProcess, list[str]]:
        with tempfile.TemporaryDirectory() as tmp:
            done = subprocess.run([str(SCRIPT), *args], capture_output=True, text=True, timeout=60,
                                  env={**os.environ, "TMPDIR": tmp}, stdin=subprocess.DEVNULL)
            return done, sorted(os.listdir(tmp))

    def test_the_script_is_executable_and_parses(self):
        self.assertTrue(os.access(SCRIPT, os.X_OK))
        subprocess.run(["bash", "-n", str(SCRIPT)], check=True)
        self.assertIn("set -euo pipefail", SCRIPT.read_text())

    def test_bad_arguments_refuse_before_any_temporary_root_exists(self):
        for args in ((), ("measure",), ("check", "--real"), ("probe", "--output-dir", "x"), ("run", "--overwrite"),
                     ("run", "--hosts=codex"), ("probe", "--repetitions", "3"), ("run", "--plugin-dir=/p"),
                     ("run", "--output", "x"), ("probe", "--rep", "3"), ("run", "--transcripts=x"), ("run", "--lim", "1")):
            with self.subTest(args=args):
                done, left = self.run_script(*args)
                self.assertEqual(done.returncode, 2, done.stderr)
                self.assertTrue(done.stderr.startswith("STOP: "), done.stderr)
                self.assertEqual(left, [])

    def test_the_plan_names_this_script_and_bounds_the_runs(self):
        plan = json.loads(PLAN.read_text())
        self.assertIs(plan["executionAuthorization"], False)
        run_plan = plan["runPlan"]
        for mode in ("check", "probe", "run"):
            self.assertTrue(run_plan["commands"][mode]["command"].startswith(f"scripts/spec080_t010_run.sh {mode}"))
        self.assertEqual(run_plan["commands"]["probe"]["maxRuns"], 1)
        self.assertEqual(run_plan["commands"]["run"]["maxRuns"], 1)
        self.assertEqual(run_plan["commands"]["run"]["maxSessions"], 180)
        self.assertEqual(run_plan["commands"]["probe"]["maxSessions"], 6)
        self.assertIn('yes spec080 t010 $MODE ${COMMIT:0:12}', SCRIPT.read_text())
        self.assertNotIn(str(Path.home()), PLAN.read_text())


if __name__ == "__main__":
    unittest.main()
