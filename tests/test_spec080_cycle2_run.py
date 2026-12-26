# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-080 T020 launcher: argument refusals and step order with stub tools (no build, no host, no model)."""

from __future__ import annotations

import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/spec080_cycle2_run.sh"
# Logs one word per step. ``FAIL`` names the step that exits 2, as a refusal of scripts/spec080_cycle2.py does.
UV = """#!/bin/sh
case "$*" in
  *"spec080_cycle2 gate"*) step=gate ;;
  *build_native_plugin.py*) step=build ;;
  *"spec080_cycle2 dry-run"*) step=dry-run ;;
  *--fake-hosts*) step=fake ;;
  *"spec080_cycle2 run"*) step=run ;;
  *"spec080_cycle2 verify-results"*) step=verify ;;
  *" -c "*) for last in "$@"; do code=$gate_json; gate_json=$last; done; exec "$REAL_PYTHON" -c "$code" "$gate_json" ;;
esac
printf '%s %s\\n' "$step" "$*" >>"$LOG"
[ "$step" != "$FAIL" ] || exit 2
[ "$step" != run ] || [ -z "$DRIVER" ] || exec "$REAL_PYTHON" "$DRIVER"
[ "$step" != gate ] || printf '%s\\n' "$GATE"
if [ "$step" = build ]; then mkdir -p "$SPEC080_WORK_ROOT/build/marketplace"; cat "$SPEC080_WORK_ROOT/constraints.txt" >>"$LOG"; echo "${PLANT:-x}" >"$SPEC080_WORK_ROOT/build/marketplace/f"; fi
exit 0
"""
# A driver process with the signal handling of the real one. Its teardown takes a moment, and it exits 3 as after an unclean one.
DRIVER = """import sys, time
from pathlib import Path
sys.path.insert(0, {root!r})
from scripts import spec080_cycle2 as c2
out = Path({out!r})
{install}
(out / "started").touch()
try:
    while out.exists() and not (out / "stop").exists():
        time.sleep(0.05)
except (SystemExit, KeyboardInterrupt) as stop:
    time.sleep({teardown})
    (out / "closed").write_text(f"{{type(stop).__name__}} {{getattr(stop, 'code', '')}}".strip())
    sys.exit(3)
"""
LAST_STEP = 'driver run "${ARGS[@]}" &\n'
TRAP = "trap forward INT TERM HUP\n"


class LauncherTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.repo, self.bin, self.log = self.tmp / "repo", self.tmp / "bin", self.tmp / "log"
        (self.repo / "scripts").mkdir(parents=True)
        shutil.copy(SCRIPT, self.repo / "scripts")
        (self.repo / "record.json").write_text("{}")
        for args in (["init", "-q"], ["add", "-A"], ["-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false",
                                                     "commit", "-qm", "x"]):
            subprocess.run(["git", "-C", str(self.repo), *args], check=True, capture_output=True)
        self.bin.mkdir()
        (self.tmp / "tmp").mkdir()
        self.stub("uv", UV)
        self.stub("node", "#!/bin/sh\necho v22.1.0\n")
        self.stub("uname", '#!/bin/sh\n[ "$1" = -s ] && echo Darwin || echo arm64\n')

    def stub(self, name: str, text: str) -> None:
        (self.bin / name).write_text(text)
        (self.bin / name).chmod(0o755)

    def launch(self, *args: str, fail: str = "", keep: bool = False, mode: str = "dev", hosts=("opencode",), record: bool = True, **env):
        gate = json.dumps({"gate": "ok", "mode": mode, "hosts": list(hosts),
                           "toolchain": {"python": "3.12.9", "pip": "25.3", "setuptools": "80.9.0"}})
        self.log.write_text("")
        argv = ["--authorization", str(self.repo / "record.json")] if record else []
        command = [str(self.repo / "scripts/spec080_cycle2_run.sh"), *argv, *args]
        options = {"text": True, "stdin": subprocess.DEVNULL,
                   "env": {"PATH": f"{self.bin}:{os.environ['PATH']}", "HOME": str(self.tmp / "home"), "TMPDIR": str(self.tmp / "tmp"),
                           "LOG": str(self.log), "FAIL": fail, "GATE": gate, "REAL_PYTHON": sys.executable, "DRIVER": "", **env}}
        if "DRIVER" in env:  # as a terminal starts it: its own process group, and no signal ignored even if this test runs with one
            return subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True,
                                    preexec_fn=lambda: [signal.signal(n, signal.SIG_DFL) for n in (signal.SIGINT, signal.SIGHUP)], **options)
        done = subprocess.run(command, capture_output=True, timeout=60, **options)
        if not keep:
            self.assertEqual(os.listdir(self.tmp / "tmp"), [])  # the temporary root is always removed
        lines = self.log.read_text().splitlines()
        return done, [line.split()[0] for line in lines if " " in line], lines

    def test_the_script_is_executable_and_parses(self):
        self.assertTrue(os.access(SCRIPT, os.X_OK))
        subprocess.run(["bash", "-n", str(SCRIPT)], check=True)

    def test_bad_arguments_and_tools_stop_before_any_step(self):
        for args in (("--model", "x"), ("--no-retry",), ("--check", "--verify-results"), ("--codex-bin",), ("run",),
                     ("--authorization", "again")):
            with self.subTest(args=args):
                done, steps, _ = self.launch(*args)
                self.assertEqual((done.returncode, steps), (2, []), done.stderr)
                self.assertTrue(done.stderr.startswith("STOP: "), done.stderr)
        self.assertEqual(self.launch(record=False)[0].returncode, 2)
        self.assertEqual(self.launch("--authorization", str(self.tmp / "none"), record=False)[0].returncode, 2)
        (self.repo / "untracked").write_text("x")
        done, steps, _ = self.launch()
        self.assertEqual((done.returncode, steps), (2, []))
        self.assertIn("not clean", done.stderr)
        (self.repo / "untracked").unlink()
        for name, text in (("node", "#!/bin/sh\necho v16.0.0\n"), ("uname", "#!/bin/sh\necho Linux\n")):
            kept = (self.bin / name).read_text()
            self.stub(name, text)
            self.assertEqual(self.launch()[0].returncode, 2)
            self.stub(name, kept)

    def test_every_step_runs_in_order_and_a_failing_one_never_reaches_the_run(self):
        order = ["gate", "build", "dry-run", "fake", "run"]
        done, steps, lines = self.launch("--opencode-bin", "/x/opencode")
        self.assertEqual((done.returncode, steps), (0, order), done.stderr)
        self.assertIn("pip==25.3", lines)
        self.assertIn("setuptools==80.9.0", lines)
        self.assertIn("--python 3.12.9 --with pip==25.3 --with setuptools==80.9.0", lines[-1])
        self.assertIn("--opencode-bin /x/opencode", lines[-1])
        self.assertIn(f"--repository {self.repo}", lines[-1])
        for n, (name, code) in enumerate((("gate", 2), ("build", 7), ("dry-run", 2), ("fake", 7), ("run", 2))):
            with self.subTest(step=name):
                done, steps, _ = self.launch(fail=name)
                self.assertEqual((done.returncode, steps), (code, order[:n + 1]), done.stderr)

    def test_a_build_that_names_the_real_home_stops(self):
        done, steps, _ = self.launch(PLANT=str(self.tmp / "home"))
        self.assertEqual((done.returncode, steps), (2, ["gate", "build"]), done.stderr)

    def test_check_stops_after_the_dry_run_and_verify_results_runs_alone(self):
        done, steps, _ = self.launch("--check")
        self.assertEqual((done.returncode, steps), (0, ["gate", "build", "dry-run", "fake"]), done.stderr)
        done, steps, _ = self.launch("--verify-results")
        self.assertEqual((done.returncode, steps), (0, ["verify"]), done.stderr)

    def test_a_failed_cleanup_leaves_a_marker_only_after_the_run_command(self):
        """``rm`` cannot remove the root here. S080-D12: exit 6, and a marker named after the record for a batch that ran."""
        self.stub("rm", "#!/bin/sh\nexit 1\n")
        marker = self.tmp / "home/.agent-braid-lab/spec080-cycle2/cleanup-failed/record"
        for args, fail in ((("--check",), ""), ((), "gate"), ((), "dry-run"), (("--verify-results",), "")):
            with self.subTest(args=args, fail=fail):
                self.assertEqual(self.launch(*args, fail=fail, keep=True)[0].returncode, 6)
                self.assertFalse(marker.exists())
        self.assertEqual(self.launch(keep=True)[0].returncode, 6)
        self.assertTrue(marker.is_file())

    def commit_script(self, text: str) -> None:
        (self.repo / "scripts/spec080_cycle2_run.sh").write_text(text)
        subprocess.run(["git", "-C", str(self.repo), "-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false",
                        "commit", "-qam", "changed"], check=True, capture_output=True)

    def stopped(self, number: int | None, group: bool, install: str = "c2.close_on_signals()", teardown: int = 1) -> tuple[int, str]:
        """Signals a launcher whose driver is running (``None``: the launcher signals itself). Returns its exit code and what the
        driver wrote when it closed."""
        for name in ("started", "closed", "stop"):
            (self.tmp / name).unlink(missing_ok=True)
        (self.tmp / "driver.py").write_text(DRIVER.format(root=str(ROOT), out=str(self.tmp), install=install, teardown=teardown))
        process = self.launch(DRIVER=str(self.tmp / "driver.py"))
        try:
            self.wait_for(lambda: (self.tmp / "started").exists() or process.poll() is not None, 60)
            if number is not None:
                self.assertIsNone(process.poll())
                (os.killpg if group else os.kill)(process.pid, number)
            self.wait_for(lambda: process.poll() is not None, 8)
            running = process.poll() is None
            (self.tmp / "stop").touch()
            code = process.wait(30)
        finally:
            if process.poll() is None:
                os.killpg(process.pid, signal.SIGKILL)
                process.wait()
        self.assertEqual(os.listdir(self.tmp / "tmp"), [])
        closed = self.tmp / "closed"
        return code, "still running" if running else closed.read_text() if closed.exists() else "not closed"

    @staticmethod
    def wait_for(done, seconds: float) -> None:
        end = time.monotonic() + seconds
        while not done() and time.monotonic() < end:
            time.sleep(0.05)

    def test_a_signal_to_the_launcher_alone_closes_the_driver_and_its_exit_code_is_returned(self):
        for number in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT):
            with self.subTest(signal=number.name):
                self.assertEqual(self.stopped(number, group=False), (3, "SystemExit 143"))

    def test_ctrl_c_reaches_the_driver_once(self):
        """The terminal signals the whole group, and the launcher forwards as well: the teardown is not interrupted."""
        self.assertEqual(self.stopped(signal.SIGINT, group=True), (3, "KeyboardInterrupt"))
        self.assertEqual(self.stopped(signal.SIGHUP, group=True), (3, "SystemExit 143"))
        every_time = ("import signal\nfor n in (signal.SIGINT, signal.SIGTERM):\n"
                      "    signal.signal(n, lambda *_: sys.exit(143))")
        # Mutation control. Its teardown is long, so that a launcher that forwards late still interrupts it; it ends with that signal.
        self.assertEqual(self.stopped(signal.SIGINT, group=True, install=every_time, teardown=6)[1], "not closed")

    def test_a_signal_right_after_the_start_of_the_driver_is_forwarded_too(self):
        """The launcher signals itself in the command after the start, before it has stored the process id."""
        text = SCRIPT.read_text()
        self.assertEqual((text.count(LAST_STEP), text.count(TRAP)), (1, 1))
        early = LAST_STEP + f'while [ ! -e "{self.tmp}/started" ]; do sleep 0.05; done; kill -TERM $$\n'
        self.commit_script(text.replace(LAST_STEP, early))
        self.assertEqual(self.stopped(None, group=False), (3, "SystemExit 143"))
        self.commit_script(text.replace(TRAP, "").replace(LAST_STEP, early + TRAP))  # mutation control: the trap comes later
        self.assertEqual(self.stopped(None, group=False), (143, "not closed"))

    def test_a_signal_before_the_start_of_the_driver_never_starts_it(self):
        text, guard = SCRIPT.read_text(), '  [ -n "$!" ] || exit 143\n'
        self.assertEqual((text.count(guard), text.count(TRAP)), (1, 1))
        early = text.replace(TRAP, TRAP + "kill -TERM $$\n")
        self.commit_script(early)
        self.assertEqual(self.stopped(None, group=False), (143, "not closed"))
        self.assertFalse((self.tmp / "started").exists())
        self.commit_script(early.replace(guard, ""))  # mutation control
        self.stopped(None, group=False)
        self.assertTrue((self.tmp / "started").exists())

    def test_mutation_control_a_foreground_driver_does_not_see_the_signal(self):
        text = SCRIPT.read_text()
        self.assertEqual(text.count(LAST_STEP), 1)
        self.commit_script(text.split(LAST_STEP)[0] + 'cycle2 run "${ARGS[@]}"\n')
        self.assertEqual(self.stopped(signal.SIGTERM, group=False)[1], "still running")

    def test_no_retry_is_added_for_codex_development_batches_only(self):
        for mode, hosts, expected in (("dev", ["codex"], True), ("dev", ["claude-code"], False),
                                      ("run", ["claude-code", "codex", "opencode"], False)):
            with self.subTest(mode=mode, hosts=hosts):
                _, steps, lines = self.launch(mode=mode, hosts=hosts)
                self.assertEqual(steps[-1], "run")
                self.assertIs("--no-retry" in lines[-1], expected)


if __name__ == "__main__":
    unittest.main()
