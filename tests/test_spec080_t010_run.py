# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-080 T010 owner command: argument refusals and the frozen run plan (no build, no host, no model)."""

from __future__ import annotations

import json
import os
import shutil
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

    def stopped_by_node(self, node_stub: str | None) -> subprocess.CompletedProcess:
        """Run ``check`` with stub uv and git, and a node stub (or none): the node guard must stop before anything else."""
        with tempfile.TemporaryDirectory() as tmp:
            bin_dir = Path(tmp) / "bin"
            bin_dir.mkdir()
            for name, body in (("uv", "exit 0"), ("git", "exit 0"), ("node", node_stub)):
                if body is not None:
                    (bin_dir / name).write_text(f"#!/bin/sh\n{body}\n")
                    (bin_dir / name).chmod(0o755)
            (bin_dir / "dirname").symlink_to(shutil.which("dirname"))
            return subprocess.run([str(SCRIPT), "check"], capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL,
                                  env={"PATH": str(bin_dir), "HOME": tmp, "TMPDIR": tmp})

    def test_a_missing_or_old_node_stops_before_any_temporary_root_exists(self):
        missing = self.stopped_by_node(None)
        self.assertEqual(missing.returncode, 2, missing.stderr)
        self.assertEqual(missing.stderr.strip(), "STOP: node is not on PATH (the Codex cell parser runs under node)")
        for old in ("v16.20.2", "v17.9.1", "v8.17.0", "v1.0.0"):
            with self.subTest(version=old):
                done = self.stopped_by_node(f'echo "{old}"')
                self.assertEqual(done.returncode, 2, done.stderr)
                self.assertTrue(done.stderr.startswith("STOP: node 18 or newer is required"), done.stderr)
        odd = self.stopped_by_node('echo "not a version"')
        self.assertEqual(odd.returncode, 2)
        self.assertIn("unexpected node version output", odd.stderr)

    def test_the_script_prints_the_node_version_and_the_driver_preflight_reports_the_parser(self):
        text = SCRIPT.read_text()
        self.assertIn("node --version", text)
        self.assertIn("printf 'node: %s", text)

    def test_the_dry_run_verifies_the_codex_binary_the_run_will_use_before_the_yes_line(self):
        text = SCRIPT.read_text()
        self.assertIn('--codex-bin "$(command -v codex)"', text.split("set -euo pipefail")[0])
        dry, yes = text.index('step "dry run"'), text.index('YES="yes spec080')
        self.assertLess(dry, yes)
        self.assertIn('${CODEX_ARGS[@]+"${CODEX_ARGS[@]}"}', text[dry:yes])
        self.assertIn("--codex-bin=*", text[:dry])
        subprocess.run(["bash", "-n", str(SCRIPT)], check=True)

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

    def lab_function(self) -> str:
        text = SCRIPT.read_text()
        self.assertIn("# BEGIN make_probe_lab", text)
        return text.split("# BEGIN make_probe_lab\n")[1].split("# END make_probe_lab")[0]

    def make_lab(self, home: Path, repo: Path) -> subprocess.CompletedProcess:
        script = f'set -euo pipefail\nstop() {{ printf "STOP: %s\\n" "$1" >&2; exit 2; }}\n{self.lab_function()}\nmake_probe_lab\nprintf "%s" "$LAB"'
        return subprocess.run(["bash", "-c", script], capture_output=True, text=True, timeout=30,
                              env={"PATH": os.environ["PATH"], "HOME": str(home), "REPO": str(repo)})

    def test_probe_lab_dir_is_outside_repo_and_0700(self):
        text = SCRIPT.read_text()
        self.assertIn('--transcripts-dir "$LAB/transcripts"', text)
        self.assertIn("probe lab directory: ", text)
        self.assertIn("scrub_copy", text)
        self.assertNotIn('cp "$results"', text)
        self.assertNotIn('chmod 0700 "$HOME/.agent-braid-lab"', text)
        self.assertIn('export SPEC080_WORK_ROOT="$WORK"', text)
        trap = text.split("cleanup() {")[1].split("\n}\n")[0]
        self.assertNotIn("$LAB", trap)
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp).resolve()
            home, repo = base / "home", base / "repo"
            home.mkdir()
            repo.mkdir()
            done = self.make_lab(home, repo)
            self.assertEqual(done.returncode, 0, done.stderr)
            lab = Path(done.stdout)
            self.assertTrue(lab.is_dir() and lab.name.startswith("probe-"))
            self.assertEqual(lab.parent, home / ".agent-braid-lab/spec080-t010")
            self.assertEqual(oct(lab.stat().st_mode & 0o777), "0o700")
            self.assertEqual(oct(lab.parent.stat().st_mode & 0o777), "0o700")
            self.assertNotIn(str(repo), str(lab.resolve()))
            # a HOME inside the repository is refused
            inside = repo / "home"
            inside.mkdir()
            refused = self.make_lab(inside, repo)
            self.assertEqual(refused.returncode, 2, refused.stderr)
            self.assertTrue(refused.stderr.startswith("STOP: "), refused.stderr)


if __name__ == "__main__":
    unittest.main()
