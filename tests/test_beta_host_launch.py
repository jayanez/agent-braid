# SPDX-License-Identifier: AGPL-3.0-only
"""No host session outside the ledger (#2054): the wrapper of the older launchers, and a list of every script that can start a host:
Python, shell and JavaScript files, and programs without a suffix.

Every host here is fake: a small program, or a function that writes down that it was called. No model is contacted."""

from __future__ import annotations

import ast
from collections import Counter
import contextlib
from datetime import datetime, timezone
import hashlib
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import types
import unittest
from unittest import mock

from scripts import beta_host_launch as launch
from scripts import beta_session_ledger as ledger_module
from scripts.beta_session_ledger import CAPS, EARMARKS, EXIT_REFUSED, HOSTS, Ledger

ROOT = Path(__file__).resolve().parents[1]
SESSIONS = {"claude-code": ["claude", "-p", "a prompt"], "codex": ["codex", "exec", "a prompt"], "opencode": ["opencode", "run", "a prompt"]}
CREDENTIAL = {"ANTHROPIC_API_KEY": "a-value-that-is-not-a-key"}
# The review scripts build a repository from the history before they start Codex; that part is replaced here.
REVIEW = """
import sys
from pathlib import Path
from scripts import beta_host_launch as launch
def build(task, record, raw, files, addendum, work, rules):
    work.mkdir(parents=True)
    return {}
load = launch.load
def without_history(name, *args):
    module = load(name, *args)
    sys.modules["driver"].load_task = lambda *_: ({}, b"", {}, [])
    sys.modules["driver"].build_work = build
    return module
launch.load = without_history
sys.exit(launch.main(sys.argv[1:]))
"""


class LedgerCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        directory = tempfile.TemporaryDirectory()
        cls.addClassCleanup(directory.cleanup)
        cls.full = Path(directory.name).resolve()
        ledger = Ledger(cls.full / "sessions")  # 150 sessions of Codex
        ledger.init()
        for purpose in EARMARKS:
            ledger.earmark(purpose, "codex", 0, release=True)
        for _ in range(CAPS["codex"]):
            ledger.reserve("codex", "probe", "subscription", 0, env={})
        ledger = Ledger(cls.full / "budget")  # EUR 40
        ledger.init()
        for purpose in EARMARKS:
            ledger.earmark(purpose, "eur", 0, release=True)
        ledger.reserve("codex", "probe", "api", 40, env={})

    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.base = Path(directory.name).resolve()
        clean = mock.patch.dict(os.environ)  # the machine that runs the tests may hold credentials
        clean.start()
        self.addCleanup(clean.stop)
        for name in list(os.environ):
            if name.startswith(("ANTHROPIC_", "CLAUDE")) or ledger_module.paid_credentials("codex", "subscription", {name: "x"}):
                del os.environ[name]
        self.ledger = Ledger(self.base / "ledger")
        self.ledger.init()

    def copy(self, name: str) -> Ledger:
        for file in (name, f"{name}.lock"):
            shutil.copyfile(self.full / file, self.base / file)
        return Ledger(self.base / name)

    def limits(self) -> list[tuple[str, Ledger, str, str, dict]]:
        """The four conditions of #2054, for Codex: the code of the refusal, the ledger, the route, the worst case, the environment."""
        return [("session-cap-reached", self.copy("sessions"), "subscription", "0", {}),
                ("budget-cap-reached", self.copy("budget"), "api", "0.01", {}),
                ("ledger-missing", Ledger(self.base / "none"), "subscription", "0", {}),
                ("paid-credential", self.ledger, "subscription", "0", CREDENTIAL)]

    def used(self) -> dict:
        return {host: row["used"] for host, row in self.ledger.summary()["sessions"].items() if row["used"]}

    def outcomes(self) -> list:
        return [event["outcome"] for event in map(json.loads, self.ledger.path.read_text().splitlines()) if event["type"] == "settle"]

    @contextlib.contextmanager
    def refused(self, code: str):
        err = io.StringIO()
        with self.assertRaises(SystemExit) as caught, contextlib.redirect_stderr(err):
            yield
        self.assertEqual(caught.exception.code, EXIT_REFUSED)
        self.assertEqual(json.loads(err.getvalue().splitlines()[-1])["refused"], code)


class ReservingTests(LedgerCase):
    """The function that takes the place of the start function of a launcher."""

    def setUp(self) -> None:
        super().setUp()
        self.started: list[list[str]] = []
        self.answer: object = types.SimpleNamespace(returncode=0, stdout="", stderr="", timed_out=False, stopped=False)

    def start(self, argv, env, *args, **kwargs):
        self.started.append(argv)
        self.open = len(self.ledger.summary()["open"])
        if isinstance(self.answer, BaseException):
            raise self.answer
        return self.answer

    def reserving(self, ledger: Ledger | None = None, route: str = "subscription", worst: str = "0"):
        return launch.reserving(self.start, ledger or self.ledger, "probe", route, worst)

    def test_each_start_is_reserved_before_and_settled_after(self) -> None:
        start = self.reserving()
        for host, argv in SESSIONS.items():
            with self.subTest(host=host):
                self.assertIs(start(argv, {}), self.answer)
                self.assertEqual(self.open, 1)  # it was in the ledger when the host started
        self.assertEqual(self.used(), dict.fromkeys(HOSTS, 1))
        self.assertEqual(self.outcomes(), ["completed"] * 3)

    def test_nothing_starts_at_a_limit(self) -> None:
        for code, ledger, route, worst, env in self.limits():
            with self.subTest(code=code), self.refused(code):
                self.reserving(ledger, route, worst)(SESSIONS["codex"], env)
        self.assertEqual((self.started, self.used()), ([], {}))

    def test_a_paid_claude_credential_of_the_host_is_refused_for_every_host_and_route(self) -> None:
        for host, argv in SESSIONS.items():
            for route, worst in (("subscription", "0"), ("api", "0.01")):
                with self.subTest(host=host, route=route), self.refused("paid-credential"):
                    self.reserving(route=route, worst=worst)(argv, CREDENTIAL)
        with self.refused("paid-credential"):  # a key that Codex would bill, on the subscription route
            self.reserving()(SESSIONS["codex"], {"CODEX_API_KEY": "x"})
        with self.refused("claude-subscription-only"):
            self.reserving(route="api", worst="0.01")(SESSIONS["claude-code"], {})
        with self.refused("worst-case-invalid"):
            self.reserving(route="api")(SESSIONS["codex"], {})
        self.assertEqual((self.started, self.used()), ([], {}))

    def test_a_command_without_a_session_is_not_counted_and_an_unknown_one_does_not_start(self) -> None:
        start = self.reserving()
        for argv in (["codex", "--version"], ["codex", "plugin", "add", "x"], ["launch", "plugin", "setup"]):
            start(argv, {})
        self.assertEqual((len(self.started), self.used()), (3, {}))
        for argv in (["codex"], ["codex", "resume"], ["claude", "a prompt"], ["claude", "--version", "-p", "a prompt"]):
            with self.subTest(argv=argv), self.refused("start-unknown"):
                start(argv, {})
        self.assertEqual(len(self.started), 3)

    def test_the_outcomes(self) -> None:
        start, result = self.reserving(), types.SimpleNamespace
        for answer, outcome in ((result(returncode=1), "failed"), (result(returncode=-9, timed_out=True), "timeout"),
                                (result(returncode=-9, stopped=True), "completed"), ((0, b"", b""), "completed"),
                                (("timeout", b"", b""), "timeout"), (OSError(), "failed"), (KeyboardInterrupt(), "interrupted")):
            self.answer = answer
            with contextlib.suppress(OSError, KeyboardInterrupt):
                start(SESSIONS["codex"], {})
            self.assertEqual(self.outcomes()[-1], outcome)
        self.assertEqual(self.used(), {"codex": 7})

    def test_the_api_route_stays_at_the_worst_case(self) -> None:
        self.reserving(route="api", worst="0.25")(SESSIONS["codex"], {"CODEX_API_KEY": "x"})
        self.assertEqual(self.ledger.summary()["eur"]["used"], 0.25)

    def test_an_error_of_the_file_is_a_refusal(self) -> None:
        with mock.patch.object(Ledger, "reserve", side_effect=PermissionError("a path")), self.refused("ledger-io"):
            self.reserving()(SESSIONS["codex"], {})
        self.assertEqual(self.started, [])


class LauncherTests(LedgerCase):
    """Real launchers with fake hosts, through the command line of the wrapper."""

    def wrapped(self, ledger: Ledger, route: str, worst: str, env: dict, *command: str,
                program: tuple[str, ...] = ("-m", "scripts.beta_host_launch")) -> tuple[int, str, str]:
        done = subprocess.run([sys.executable, *program, "--ledger", str(ledger.path), "--purpose", "probe",
                               "--route", route, "--worst-case-eur", worst, "--", *command], cwd=ROOT, env={**os.environ, **env},
                              capture_output=True, text=True, timeout=120)
        return done.returncode, done.stdout, done.stderr

    def every_limit(self, *command: str) -> None:
        for code, ledger, route, worst, env in self.limits():
            with self.subTest(code=code):
                status, _, err = self.wrapped(ledger, route, worst, env, *command)
                self.assertEqual((status, json.loads(err.splitlines()[-1])["refused"]), (EXIT_REFUSED, code), err)

    def test_the_pinned_driver(self) -> None:
        sign_in = self.base / "sign-in"
        (sign_in / "codex").mkdir(parents=True, mode=0o700)
        sign_in.chmod(0o700)
        (sign_in / "codex/auth.json").write_text("{}")
        log = self.base / "starts"
        os.environ["FAKE_LOG"] = str(log)
        command = ("scripts.spec069_native_runs", "--check-login", "codex", "--fake-hosts", "--auth", "subscription",
                   "--auth-profile-dir", str(sign_in))
        self.every_limit(*command)
        self.assertFalse(log.exists())  # no fake host ran
        self.assertEqual(self.used(), {})
        status, out, err = self.wrapped(self.ledger, "subscription", "0", {}, *command)
        self.assertEqual((status, json.loads(out)["ok"]), (0, True), err)
        self.assertEqual(len(log.read_text().splitlines()), 1)
        self.assertEqual((self.used(), self.outcomes()), ({"codex": 1}, ["completed"]))

    def test_the_packaged_lightning_command(self) -> None:
        home = ("--home", str(self.base / "home"))
        init = ("agent_braid.cli", "lightning", "init", *home, "--non-interactive", "--algorithm", "baseline", "--hosts", "claude-code",
                "--repetitions", "1", "--max-rollouts", "10")
        preview = json.loads(self.wrapped(self.ledger, "subscription", "0", {}, *init)[1])
        self.assertEqual(self.wrapped(self.ledger, "subscription", "0", {}, *init, "--apply", "--preview-digest", preview["previewDigest"])[0], 0)
        run = ("agent_braid.cli", "lightning", "run", *home, "--fake-hosts")
        full = Ledger(self.base / "claude")
        full.init()
        full.earmark("publication", "claude-code", 0, release=True)
        full.earmark("measurement", "claude-code", 148)
        status, _, err = self.wrapped(full, "subscription", "0", {}, *run)  # two free sessions of ten
        self.assertEqual((status, json.loads(err.splitlines()[-1])["refused"]), (EXIT_REFUSED, "sessions-earmarked"), err)
        self.assertEqual(full.summary()["sessions"]["claude-code"]["used"], 2)
        status, out, err = self.wrapped(self.ledger, "subscription", "0", {}, *run)
        self.assertEqual((status, json.loads(out)["completed"]), (0, 10), err)
        self.assertEqual(self.used(), {"claude-code": 10})

    def test_the_codex_capture(self) -> None:
        from scripts import har_codex_capture as capture
        log, codex, sign_in = self.base / "starts", self.base / "codex", self.base / "auth"
        codex.write_text(f"#!/bin/sh\n[ \"$1\" != --version ] || {{ echo codex-cli 0.170.0; exit; }}\n"
                         f"[ \"$1\" != login ] || {{ echo Logged in using ChatGPT; exit; }}\necho \"$1\" >> '{log}'\n")
        codex.chmod(0o755)
        sign_in.mkdir(mode=0o700)
        (sign_in / "auth.json").write_text("{}")

        def run() -> int:
            with contextlib.redirect_stdout(io.StringIO()):
                return capture.main([], codex=codex, auth_dir=sign_in, private_base=Path(tempfile.mkdtemp(dir=self.base)), evidence_dir=self.base / "evidence")

        with self.refused("ledger-needed"):  # started directly
            run()
        original = capture.run_once
        for code, ledger, route, worst, env in self.limits():
            with mock.patch.object(capture, "run_once", launch.reserving(original, ledger, "probe", route, worst)), \
                    mock.patch.object(capture, "child_env", lambda *_, env=env: {"PATH": "/usr/bin:/bin", **env}), \
                    self.subTest(code=code), self.refused(code):
                run()
        self.assertFalse(log.exists())
        with mock.patch.object(capture, "run_once", launch.reserving(original, self.ledger, "probe", "subscription", "0")):
            self.assertEqual(run(), 0)
        self.assertEqual((log.read_text(), self.used()), ("exec\n" * capture.RUNS, {"codex": capture.RUNS}))

    def test_the_review_scripts_reserve_one_session_for_each_task(self) -> None:
        log, programs = self.base / "starts", self.base / "bin"
        programs.mkdir()
        (programs / "npx").write_text(f"""#!/bin/sh
[ "$3" != --version ] || {{ echo codex-cli 0.177.4; exit; }}
echo "$3" >> '{log}'
while [ "$1" != -o ]; do shift; done
echo '{{}}' > "$2"
""")
        (programs / "npx").chmod(0o755)
        os.environ["PATH"] = f"{programs}{os.pathsep}{os.environ['PATH']}"
        review = self.base / "review.json"
        review.write_text("{}")
        digest = hashlib.sha256(b"{}").hexdigest()
        two = ("--task", "pr-1134", "--task", "pr-1045")
        for number, (name, sessions, arguments) in enumerate((
                ("driver.py", 2, (*two, "--corpus-commit", "HEAD")), ("driver_supplementary.py", 2, two),
                ("critique.py", 1, ("--task", "pr-1134", "--corpus-commit", "HEAD", "--policy", str(review), "--claude-review", str(review),
                                    "--claude-sha256", digest, "--codex-review", str(review), "--codex-sha256", digest)))):
            def start(ledger, route, worst, env, out):
                return self.wrapped(ledger, route, worst, env, launch.TOOLING + name, *arguments, "--out", str(self.base / f"{number}-{out}"),
                                    program=("-c", REVIEW))
            with self.subTest(name=name):
                log.unlink(missing_ok=True)
                for code, ledger, route, worst, env in self.limits():
                    status, _, err = start(ledger, route, worst, env, code)
                    self.assertEqual((status, json.loads(err.splitlines()[-1])["refused"]), (EXIT_REFUSED, code), err)
                self.assertFalse(log.exists())
                before = self.used().get("codex", 0)
                status, _, err = start(self.ledger, "subscription", "0", {}, "all")
                self.assertEqual((status, log.read_text()), (0, "exec\n" * sessions), err)
                self.assertEqual(self.used(), {"codex": before + sessions})
                if sessions == 2:  # one session is free: the second task does not start
                    log.unlink()
                    last = Ledger(self.base / f"last-{number}")
                    last.init()
                    last.earmark("publication", "codex", 0, release=True)
                    last.earmark("measurement", "codex", CAPS["codex"] - 1)
                    status, _, err = start(last, "subscription", "0", {}, "one")
                    self.assertEqual((status, log.read_text()), (EXIT_REFUSED, "exec\n"), err)

    def test_a_script_of_several_sessions_is_not_counted_as_one(self) -> None:
        """``beta_session_ledger.py run`` counts one session for its command."""
        marker = self.base / "started"
        run = ("lightning", "run", "--fake-hosts")
        for arguments in ((str(ROOT / launch.TOOLING / "driver.py"),), (str(ROOT / launch.TOOLING / "resume_amended.py"),),
                          (str(ROOT / "scripts/spec069_native_runs.py"),), ("scripts.spec080_cycle2",), ("-mscripts.spec069_native_runs",),
                          ("-Im", "scripts.spec069_native_runs"), ("-Imscripts.spec069_native_runs",), ("agent_braid.cli", *run),
                          ("-m", "agent_braid", *run), ("-magent_braid", *run), ("-Imagent_braid.cli", *run), ("agent-braid", *run),
                          ("/a/venv/bin/agent-braid", *run), (str(ROOT / "agent_braid/__main__.py"), *run), (str(ROOT / "agent_braid"), *run)):
            command = ["/bin/sh", "-c", 'touch "$0"', str(marker), *arguments]
            err = io.StringIO()
            with self.subTest(arguments=arguments), contextlib.redirect_stderr(err):
                status = ledger_module.main(["--ledger", str(self.ledger.path), "run", "--host", "codex", "--purpose", "probe",
                                             "--route", "subscription", "--", *command])
                self.assertEqual((status, json.loads(err.getvalue())["refused"]), (EXIT_REFUSED, "several-sessions"))
        self.assertEqual((marker.exists(), self.used()), (False, {}))

    def test_a_command_of_one_session_is_not_refused(self) -> None:
        for command in (["claude", "-p", "read scripts/spec069_native_runs.py and lightning"], ["codex", "exec", "-mgpt", "a prompt"],
                        ["claude", "-p", "x", "--plugin-dir", "integrations/agent-braid"], ["agent-braid", "doctor"], ["claude", "-p", "lightning"]):
            with self.subTest(command=command):
                self.assertIsNone(launch.starts_several(command))

    def test_the_probe_of_the_nested_schema(self) -> None:
        """The command of its docstring, with fake hosts and a value that is not a key."""
        status, out, err = self.wrapped(self.ledger, "api", "0.01", {"CODEX_API_KEY": "a-value-that-is-not-a-key"}, "scripts.spec069_host_probe",
                                        "--hosts", "codex", "--model", "codex=a-model", "--fake-hosts", "--output", str(self.base / "probe.json"))
        self.assertEqual((status, set(self.outcomes())), (0, {"completed"}), err)
        self.assertEqual(self.used(), {"codex": 3})
        self.assertNotIn("declared-limit", out)

    def test_the_sessions_of_the_heldout_driver(self) -> None:
        """``RealSession`` also starts the sessions of the second cycle and of the offline check."""
        from agent_braid import lightning_hosts
        from scripts import spec080_heldout_runs as heldout
        started = []

        def start(argv, env, *args):
            started.append(argv)
            return subprocess.CompletedProcess(argv, 0, "", "")

        context = {"env": {}, "profile": None, "protected": [], "sandbox": None, "timeout": 1, "max_turns": 1}
        session = heldout.RealSession(types.SimpleNamespace(name="opencode", binary="opencode", model=None), context)
        with mock.patch.object(lightning_hosts, "run_process", launch.reserving(start, self.ledger, "probe", "subscription", "0")):
            turn = session.start("a prompt", self.base)
            session.resume(turn, "again", self.base)  # a retry is a start of its own
        self.assertEqual((len(started), self.used()), (2, {"opencode": 2}))
        with mock.patch.object(lightning_hosts, "run_process", launch.reserving(start, Ledger(self.base / "none"), "probe", "subscription", "0")), \
                self.refused("ledger-missing"):
            session.start("a prompt", self.base)
        self.assertEqual(len(started), 2)

    def test_every_launcher_gets_the_reserving_function(self) -> None:
        code = ("import sys\nfrom scripts import beta_host_launch as launch\nfrom scripts.beta_session_ledger import Ledger\n"
                "module = launch.load(sys.argv[1], Ledger(sys.argv[2]), 'probe', 'subscription', '0')\n"
                "name = launch.LAUNCHERS[sys.argv[1]][1]\n"
                "found = [vars(m)[name] for m in list(sys.modules.values()) if name in getattr(m, '__dict__', {})]\n"
                "assert found and all(getattr(start, 'reserves', False) for start in found) and callable(module.main)\n")
        for launcher in launch.LAUNCHERS:
            with self.subTest(launcher=launcher):
                done = subprocess.run([sys.executable, "-c", code, launcher, str(self.ledger.path)], cwd=ROOT, capture_output=True, text=True, timeout=60)
                self.assertEqual(done.returncode, 0, done.stderr)

    def test_a_launcher_that_is_not_in_the_list_is_refused(self) -> None:
        status, _, err = self.wrapped(self.ledger, "subscription", "0", {}, "scripts.pi_host_capture", "--pi", "/bin/echo")
        self.assertEqual((status, json.loads(err)["refused"]), (EXIT_REFUSED, "launcher-unknown"))
        status, _, err = self.wrapped(self.ledger, "subscription", "0", {}, launch.TOOLING + "resume_amended.py")
        self.assertEqual((status, json.loads(err)["refused"]), (EXIT_REFUSED, "launcher-unknown"))


# ----------------------------------------------------------------------------
# Every script that can start a host
# ----------------------------------------------------------------------------
# These reserve in their own code.
RESERVES = {"scripts/beta_measurement.py", "scripts/beta_session_ledger.py", "scripts/qualify_beta_candidate.py",
            "scripts/spec061_inbox_acceptance.py", "scripts/spec094_measure.py"}
WRAPPED = {name.replace(".", "/") + ".py" for name in launch.LAUNCHERS}
# Of those, the ones that do not call ``require``: a record holds the hash of their bytes, or, for the packaged command, its users have
# no ledger. Started directly, they reserve nothing.
CYCLE2 = "specs/080-harness-skill-every-host/evidence/cycle2-manifest.json"
PINNED = {
    "scripts/spec069_native_runs.py": CYCLE2,
    "scripts/spec080_cycle2.py": CYCLE2,
    "scripts/spec080_heldout_runs.py": CYCLE2,
    "scripts/spec090_stop_check.py": "specs/090-lightning-evaluation-v2/prompts/stop-check/FREEZE.json",
    "scripts/spec090_stop_check_2.py": "specs/090-lightning-evaluation-v2/prompts/stop-check-2/FREEZE.json",
}
PACKAGED = "agent_braid/cli.py"
NATIVE_RUNS_SHA256 = "9d0394fa"
# The review scripts of SPEC-082, whose bytes review records hold. The wrapper counts each task of the first three.
CODEX_REVIEWS = "specs/082-harness-task-qa-infra-controls/corpus/reviews/"
REVIEWS = {
    launch.TOOLING + "critique.py": CODEX_REVIEWS + "codex/index.json",
    launch.TOOLING + "driver.py": CODEX_REVIEWS + "codex-supplementary/pr-1045.json",
    launch.TOOLING + "driver_supplementary.py": CODEX_REVIEWS + "codex-supplementary/pr-1045.json",
}
# These refuse to start a session, and ``RefusedTests`` shows it.
REFUSED = {
    "scripts/har_otel_h1_launch.sh": "its run mode stops; the lab account cannot open the ledger",
    "scripts/har_t008_launch.sh": "starts har_t008_unit.py",
    "scripts/har_t008_unit.py": "the window of its cohort ended on 2026-12-22",
    "scripts/har_t009_lab.py": "only --plan runs",
    "scripts/har_t014_cohort.py": "it refuses the owner terms it pins, which name an older issuance",
    "scripts/har_t014_launch.sh": "starts har_t014_cohort.py",
    "scripts/pi_host_capture.py": "Pi is not a host of the ledger",
    "scripts/spec080_cycle2_run.sh": "it needs an authorization record in the repository, and there is none",
    "scripts/spec080_t010_run.sh": "its probe and run modes stop",
}
# Nothing in these stops a session, and nothing counts it. Their bytes are pinned (SPEC-065, and SPEC-086 for the H1 driver), and they
# run in another account, which cannot open the ledger. They need root, the pinned installation and a line typed in a terminal. The plan
# does not use them. A new entry here is a decision to record, not a way past this test.
UNCOUNTED = {"scripts/har_otel_h1_run.py", "scripts/har_t009_attempt.py", "scripts/har_t009_launch.sh"}
# It starts ``driver_supplementary.py`` once for each task of a pass that is closed, and a record holds its bytes. The wrapper and
# ``beta_session_ledger.py run`` refuse it; started directly, nothing counts its sessions.
RESUME = {launch.TOOLING + "resume_amended.py": CODEX_REVIEWS + "codex-supplementary/preregistration-amendment-1.json"}
# Code that starts hosts for the scripts above and has no command of its own.
LIBRARY = {f"agent_braid/{name}.py" for name in (
    "harness_containment_macos", "harness_hosts_native", "harness_qualification_probes", "harness_t014_native", "harness_transport_claude",
    "lightning_algorithm", "lightning_apo", "lightning_arm", "lightning_cli", "lightning_gepa", "lightning_hosts", "lightning_runner",
    "tooling_hosts", "tooling_supervisor")} | {"agent_braid/__main__.py", "agent_braid/tooling_cli.py"}  # the last two only call cli.py
# Found by the search below, read, and no session starts from them. The reason is that of the group.
NO_SESSION = {
    "takes constants or helpers from a file above and calls no start function": (
        "agent_braid/lightning_gate_a.py", "agent_braid/lightning_gate_b.py", "scripts/har_t008_reading_answer.py",
        "scripts/spec072_holdout_fingerprints.py", "scripts/spec078_build_set.py", "scripts/spec080_codex_sandbox.py",
        "scripts/spec080_probe_usage.py", "scripts/spec090_freeze.py", "scripts/spec090_pilot.py", "scripts/spec090_static_gate0.py",
        "agent_braid/tooling_resources.py", "agent_braid/tooling_source_runtime.py"),
    "measures the local telemetry through cli.main, never with its lightning command": (
        "specs/046-local-technical-telemetry/measure_overhead.py", "specs/086-harness-otel-telemetry/evidence/t011-measure.py"),
    "runs a host only for its version, its plugins or its settings": (
        "agent_braid/lightning_levers.py", "agent_braid/plugin_support.py", "install.sh", "scripts/check_public_tags.py", "scripts/har_opencode_capture.py", "scripts/measure_first_answer.py",
        "scripts/reproduce_native_plugin.py", "scripts/try_managed_settings.py"),
    "runs the app-server of Codex or a collector, with no turn of a model": (
        "agent_braid/tooling_claude_observer.py", "agent_braid/tooling_codex_observer.py", "scripts/capture_m4_codex.py"),
    "copies, checks or builds a host program and does not run it": (
        "scripts/har_harbor_gates.py", "scripts/har_otel_h1_install.sh", "scripts/har_t008_install.sh", "scripts/har_t009_setup.py",
        "scripts/har_t009_verify.py", "scripts/har_t014_install.sh"),
    "runs Git, Python, containers or tests, and names a host only in data, file names or text": (
        "agent_braid/harness_tools.py", "agent_braid/plugin_registry.py", "examples/journey/run_journey.py",
        "scripts/build_native_plugin.py", "scripts/capture_feature_evidence.py",
        "scripts/capture_m0_closure_evidence.py", "scripts/check_notices_release.py", "scripts/har_corpus_tasks.py", "scripts/host_scan.py",
        "scripts/run_m05_clean_room.py", "scripts/run_m1_clean_room.py", "scripts/run_m2_clean_room.py",
        "scripts/run_m45_engineering_readiness.py", "scripts/run_m45_lifecycle_acceptance.py", "scripts/run_m45_mcp_acceptance.py", "scripts/run_m45_program_acceptance.py",
        "scripts/run_m45_skills_acceptance.py", "scripts/run_public_preview_clean_room.py", "scripts/run_tooling_controls.py",
        "scripts/spec069_capture_p1_evidence.py", "scripts/spec069_capture_t005_evidence.py", "scripts/spec071_capture_evidence.py",
        "scripts/spec070_capture_evidence.py", "scripts/spec072_capture_evidence.py", "scripts/spec074_capture_evidence.py",
        "scripts/spec075_capture_evidence.py", "specs/041-ai-tooling-skills/evidence/extract_observational_receipts.py",
        "scripts/spec_kit.py", "scripts/test_spec_kit_integration.py", "scripts/validate_change.py",
        "scripts/validate_m0_closure.py", "scripts/validate_spec_kit.py", "scripts/verify_installed_tooling.py"),
    "a workflow of Claude Code: its agents belong to the session of the person who runs it": (
        "integrations/agent-braid/plugin/workflows/braid-gate.js", "research/g0-claude-workflows/workflow_template.js"),
}
STARTERS = RESERVES | WRAPPED | REVIEWS.keys() | RESUME.keys() | REFUSED.keys() | UNCOUNTED | LIBRARY
KNOWN = STARTERS | {path for paths in NO_SESSION.values() for path in paths}
# How often the words that start a session (``claude -p``, ``codex exec``, ``opencode run``) stand in the files above, whatever they mean
# there: most are a subcommand, or ``ps -p``. It fails when a file that was read gets a new one. Read that line, reserve its session,
# and change the count. A start with other words, or with a word put together at run time, is not seen.
#
# ``LAUNCHER_NAMES``, below it, does the same for a start through a launcher, for the files of ``NO_SESSION``.
SESSION_WORDS = {
    "agent_braid/harness_containment_macos.py": {"-p": 2},
    "agent_braid/harness_qualification_probes.py": {"-p": 3, "exec": 1, "run": 1},
    "agent_braid/harness_tools.py": {"run": 1},
    "agent_braid/lightning_cli.py": {"run": 3},
    "agent_braid/lightning_hosts.py": {"-p": 1},
    "agent_braid/lightning_runner.py": {"-p": 1},
    "agent_braid/tooling_claude_observer.py": {"exec": 1},
    "agent_braid/tooling_codex_observer.py": {"exec": 1},
    "agent_braid/tooling_hosts.py": {"--print": 1, "exec": 1},
    "examples/journey/run_journey.py": {"run": 1},
    "scripts/beta_measurement.py": {"--print": 1, "-p": 5, "exec": 9, "run": 4},
    "scripts/beta_session_ledger.py": {"run": 3},
    "scripts/har_codex_capture.py": {"exec": 1},
    "scripts/har_harbor_gates.py": {"run": 5},
    "scripts/har_opencode_capture.py": {"-p": 1},
    "scripts/har_t009_setup.py": {"run": 2},
    "scripts/measure_first_answer.py": {"run": 1},
    "scripts/pi_host_capture.py": {"-p": 1},
    "scripts/qualify_beta_candidate.py": {"-p": 2},
    "scripts/spec069_host_probe.py": {"-p": 1, "exec": 1, "run": 1},
    "scripts/spec069_native_runs.py": {"-p": 2, "exec": 2, "run": 1},
    "scripts/spec080_codex_offline_check.py": {"exec": 1},
    "scripts/spec080_codex_sandbox.py": {"-p": 2},
    "scripts/spec080_cycle2.py": {"run": 11},
    "scripts/spec080_heldout_runs.py": {"-p": 1, "exec": 5, "run": 1},
    "scripts/spec090_gate_a_run.py": {"run": 2},
    "scripts/spec090_pilot_run.py": {"run": 2},
    "scripts/spec090_stop_check.py": {"run": 2},
    "scripts/spec090_stop_check_2.py": {"run": 2},
    "scripts/spec091_factorial_run.py": {"run": 3},
    "scripts/spec091_pilot_run.py": {"run": 3},
    "scripts/spec091_screening_run.py": {"run": 3},
    "scripts/spec094_measure.py": {"-p": 1, "run": 3},
    "specs/082-harness-task-qa-infra-controls/corpus/reviews/tooling/driver.py": {"exec": 1},
    "specs/082-harness-task-qa-infra-controls/corpus/reviews/tooling/driver_supplementary.py": {"exec": 1},
}
# The launchers and start functions that the files of ``NO_SESSION`` name, each read: constants, helpers, tests, records and version
# checks. It fails when such a file names one more.
LAUNCHER_NAMES = {
    "agent_braid/lightning_gate_a.py": {"lightning_runner"},
    "agent_braid/lightning_gate_b.py": {"lightning_runner"},
    "agent_braid/plugin_registry.py": {"lightning"},
    "agent_braid/tooling_resources.py": {"tooling_supervisor"},
    "agent_braid/tooling_source_runtime.py": {"tooling_supervisor"},
    "scripts/check_notices_release.py": {"beta_session_ledger", "qualify_beta_candidate", "spec094_measure"},
    "scripts/check_public_tags.py": {"qualify_beta_candidate"},
    "scripts/har_otel_h1_install.sh": {"har_otel_h1_launch"},
    "scripts/har_t008_install.sh": {"har_t008_launch"},
    "scripts/har_t008_reading_answer.py": {"har_t014_cohort"},
    "scripts/har_t009_setup.py": {"har_t009_attempt"},
    "scripts/har_t014_install.sh": {"har_t014_launch"},
    "scripts/host_scan.py": {"beta_measurement", "driver", "lightning", "lightning_hosts", "lightning_runner", "spec069_host_probe", "spec069_native_runs",
        "spec080_cycle2", "spec080_heldout_runs", "tooling_cli", "tooling_hosts"},
    "scripts/measure_first_answer.py": {"qualify_beta_candidate"},
    "scripts/run_m45_engineering_readiness.py": {"tooling_supervisor"},
    "scripts/run_m45_lifecycle_acceptance.py": {"runner.run"},
    "scripts/run_m45_mcp_acceptance.py": {"tooling_cli"},
    "scripts/spec069_capture_p1_evidence.py": {"driver", "lightning_hosts", "spec069_native_runs"},
    "scripts/spec069_capture_t005_evidence.py": {"driver", "spec069_host_probe", "spec069_native_runs"},
    "scripts/spec070_capture_evidence.py": {"lightning_cli"},
    "scripts/spec071_capture_evidence.py": {"driver", "lightning_cli", "lightning_hosts", "lightning_runner", "spec069_native_runs"},
    "scripts/spec072_capture_evidence.py": {"critique", "lightning", "lightning_algorithm", "lightning_apo", "lightning_arm",
        "lightning_gepa", "lightning_hosts", "lightning_runner", "spec069_native_runs", "spec072_development_arms", "spec072_heldout"},
    "scripts/spec072_holdout_fingerprints.py": {"lightning_runner"},
    "scripts/spec074_capture_evidence.py": {"driver", "lightning", "lightning_cli", "lightning_hosts"},
    "scripts/spec075_capture_evidence.py": {"lightning_cli"},
    "scripts/spec078_build_set.py": {"lightning_runner"},
    "scripts/spec080_codex_sandbox.py": {"lightning_hosts"},
    "scripts/spec080_probe_usage.py": {"spec080_cycle2"},
    "scripts/spec090_freeze.py": {"lightning_runner", "spec090_pilot_run"},
    "scripts/spec090_pilot.py": {"lightning_runner"},
    "scripts/spec090_static_gate0.py": {"lightning_runner"},
    "specs/046-local-technical-telemetry/measure_overhead.py": {"cli"},
    "specs/086-harness-otel-telemetry/evidence/t011-measure.py": {"cli"},
}

SKIPPED = {"tests", ".git", ".specify", ".claude", ".agents", "build", "dist", "node_modules"}
PROCESS = re.compile(r"\b(Popen|posix_spawnp?|execl\w*|execvp?e?|spawn[lv]\w*|create_subprocess_\w+|check_call|check_output|getoutput)\b"
                     r"|\bos\.(system|popen)\b|\bpty\.|\bsubprocess\b")
HOST = re.compile(r"(?<![\w-])(claude|codex|opencode|pi)(?!\w)", re.I)
START_NAMES = re.compile(r"\b(run_process|run_once|run_lab_session|run_native_unit|run_supervised|RealSession|SandboxedHost|OptimizerChannel|run_arm"
                         r"|run_host|check_login)\b|\brunner(_mod)?\.run\(|\.launch\(")
JAVASCRIPT = (".js", ".cjs", ".mjs", ".ts")
JAVASCRIPT_PROCESS = re.compile(r"\bchild_process\b|\bBun\.|\bexeca\b|\$`")
SESSION_WORD = re.compile(r"-p|--print|exec|run")
# Options may stand between the host and the word, on one line.
SESSION_COMMAND = re.compile(r"(?<![\w-])(?:claude|codex|opencode)[\"']?\s+(?:[^\n;|&]*?\s)??(-p|--print|exec|run)(?![\w-])")
# The packaged command that starts sessions, as one argument or inside a command line.
LIGHTNING = r"^lightning$|\blightning\s+run\b"


def program_files() -> list[Path]:
    """Python, shell and JavaScript files, and the ones without a suffix that can be executed or name their interpreter."""
    found = []
    for directory, names, files in os.walk(ROOT):
        names[:] = [n for n in names if n not in SKIPPED and not (Path(directory, n) / "pyvenv.cfg").exists()]
        for path in (Path(directory, name) for name in files):
            if path.suffix in (".py", ".sh", *JAVASCRIPT) or (not path.suffix and path.is_file()
                                                             and (os.access(path, os.X_OK) or path.read_bytes()[:2] == b"#!")):
                found.append(path)
    return sorted(found)


def without_comments(path: str, text: str) -> str:
    """With the lines that a backslash continues in one."""
    lines = [line for line in text.splitlines() if not line.lstrip().startswith("//" if path.endswith(JAVASCRIPT) else "#")]
    return "\n".join(lines).replace("\\\n", " ")


def code_strings(tree: ast.AST) -> list[str]:
    """The string constants, without docstrings."""
    docs = {id(node.body[0].value) for node in ast.walk(tree)
            if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and node.body and isinstance(node.body[0], ast.Expr)}
    return [node.value for node in ast.walk(tree) if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in docs]


def imported(tree: ast.AST, path: str) -> set[str]:
    """The files of the repository that ``path`` imports, wherever in the code."""
    here, names = path.rsplit("/", 1)[0] if "/" in path else "", set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names |= {alias.name for alias in node.names}
        elif isinstance(node, ast.ImportFrom):
            base = ".".join([*(here.split("/") if node.level else []), *([node.module] if node.module else [])])
            names |= {base, *(f"{base}.{alias.name}" for alias in node.names)}
    places = {f"{prefix}{name.replace('.', '/')}.py" for name in names for prefix in ("", "scripts/", f"{here}/")}
    return places - {path}


def session_words(path: str, text: str) -> dict[str, int]:
    """How often each word of ``SESSION_WORD`` is a whole string of a Python file, or stands after the name of a host in any file."""
    strings = code_strings(ast.parse(text)) if path.endswith(".py") else [without_comments(path, text)]
    return dict(Counter(value for value in strings if SESSION_WORD.fullmatch(value))
                + Counter(word for value in strings for word in SESSION_COMMAND.findall(value)))


def launcher_pattern(starters: set[str]) -> re.Pattern[str]:
    stems = (rf"\b{re.escape(Path(s).stem)}\b" for s in sorted(starters) if "/__main__" not in s and s != PACKAGED)
    return re.compile("|".join([LIGHTNING, *stems]))


def launcher_names(path: str, text: str) -> set[str]:
    """The launchers that a file imports or names in its strings, and the start functions that it names."""
    names = {match.group().strip(".(") for match in START_NAMES.finditer(text)}
    strings = [without_comments(path, text)]
    if path.endswith(".py"):
        tree = ast.parse(text)
        strings = code_strings(tree)
        names |= {Path(file).stem for file in imported(tree, path) & STARTERS}
    return names | {match.group().split()[0] for value in strings for match in launcher_pattern(STARTERS).finditer(value)}


def can_start_a_host(path: str, text: str, starters: set[str] = STARTERS) -> str:
    """Why ``path`` needs an entry, or an empty string. It finds more than the real ones; a host named only at run time is not seen.

    It says nothing about a file that has its entry already: that entry rests on one reading. ``SESSION_WORDS`` notices a later start
    with the usual words of a host, and ``LAUNCHER_NAMES`` one through a launcher that a file of ``NO_SESSION`` did not name before.
    A new use of a launcher that the file named already, or any launcher in the other lists, is not noticed."""
    stems = launcher_pattern(starters)
    if path.endswith(JAVASCRIPT):
        code = without_comments(path, text)
        if re.search(r"\bagent\(", code):
            return "a workflow that starts agents"
        return "starts processes and names a host or a launcher" if JAVASCRIPT_PROCESS.search(code) and (HOST.search(code) or stems.search(code)) else ""
    if not path.endswith(".py"):
        code = without_comments(path, text)
        return "a script that names a host or a launcher" if HOST.search(code) or stems.search(code) else ""
    tree = ast.parse(text)
    if used := imported(tree, path) & starters:
        return "imports " + ", ".join(sorted(used))
    if PROCESS.search(text) and any(HOST.search(value) or stems.search(value) for value in code_strings(tree)):
        return "starts processes and names a host or a launcher"
    return ""


class GuardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.found = {}
        for file in program_files():
            path = file.relative_to(ROOT).as_posix()
            if why := can_start_a_host(path, file.read_text(encoding="utf-8")):
                cls.found[path] = why

    def test_every_script_that_can_start_a_host_is_counted_or_refused(self) -> None:
        missing = {path: why for path, why in self.found.items() if path not in KNOWN and path != "scripts/beta_host_launch.py"}
        self.assertEqual(missing, {}, "reserve its sessions (scripts/beta_host_launch.py) or make it refuse, and add it to the lists of this file")

    def test_the_lists_name_real_files_once(self) -> None:
        lists = [RESERVES, WRAPPED, set(REVIEWS), set(RESUME), set(REFUSED), UNCOUNTED, LIBRARY, *map(set, NO_SESSION.values())]
        self.assertEqual(sum(map(len, lists)), len(KNOWN))
        self.assertEqual([path for path in KNOWN if not (ROOT / path).is_file()], [])

    def test_the_search_finds_a_new_launcher(self) -> None:
        for path, text in (("scripts/new.py", "import subprocess\nsubprocess.run(['claude', '-p', 'x'])\n"),
                           ("scripts/new.py", "def f():\n    from scripts import spec069_native_runs as d\n    d.main([])\n"),
                           ("scripts/new.py", "import har_t008_unit\n"),
                           ("agent_braid/new.py", "from .lightning_hosts import run_process\n"),
                           ("scripts/new.py", "import subprocess\nsubprocess.run(['python3', '-m', 'scripts.spec080_heldout_runs'])\n"),
                           ("scripts/new.py", "import subprocess\nsubprocess.run(['agent-braid', 'lightning', 'run'])\n"),
                           ("scripts/new.sh", "agent-braid lightning run\n"),
                           ("scripts/new.sh", "#!/bin/sh\nexec codex exec x\n"), ("scripts/new.sh", "python3 scripts/har_t009_lab.py\n"),
                           ("scripts/new", "#!/bin/sh\nclaude -p x\n"),
                           ("scripts/new.mjs", "import { spawnSync } from 'node:child_process'\nspawnSync('codex', ['exec', 'x'])\n"),
                           ("scripts/new.js", "await agent('a prompt')\n")):
            self.assertTrue(can_start_a_host(path, text), text)
        self.assertFalse(can_start_a_host("scripts/new.py", "import subprocess\nsubprocess.run(['git', 'status'])\n"))

    def test_a_file_that_was_read_gets_no_new_start(self) -> None:
        self.maxDiff = None
        found = {path: words for path in sorted(KNOWN) if (words := session_words(path, (ROOT / path).read_text(encoding="utf-8")))}
        self.assertEqual(found, SESSION_WORDS)
        for path, text, word in (("scripts/measure_first_answer.py", "subprocess.run(['claude', '-p', 'x'])\n", "-p"),
                                 ("scripts/spec094_measure.py", "subprocess.run(['codex', 'exec', 'x'])\n", "exec"),
                                 ("scripts/try_managed_settings.py", "subprocess.run('opencode run x', shell=True)\n", "run"),
                                 ("install.sh", "claude -p x\n", "-p"), ("install.sh", 'claude --model x -p "hello"\n', "-p"),
                                 ("install.sh", "codex -c a=b \\\n  exec x\n", "exec")):
            with self.subTest(path=path):
                words = session_words(path, (ROOT / path).read_text(encoding="utf-8") + "\n" + text)
                self.assertEqual(words, {**SESSION_WORDS.get(path, {}), word: SESSION_WORDS.get(path, {}).get(word, 0) + 1})

    def test_two_hosts_on_one_line_are_two_starts(self) -> None:
        self.assertEqual(SESSION_COMMAND.findall("diff <(claude -p a) <(codex exec b)"), ["-p", "exec"])
        self.assertEqual(SESSION_COMMAND.findall("claude -p run"), ["-p"])

    def test_a_file_without_a_session_names_no_new_launcher(self) -> None:
        self.maxDiff = None
        read = {path: (ROOT / path).read_text(encoding="utf-8") for paths in NO_SESSION.values() for path in paths}
        self.assertEqual({path: names for path, text in sorted(read.items()) if (names := launcher_names(path, text))}, LAUNCHER_NAMES)
        for path, text, name in (
                ("scripts/try_managed_settings.py", "from scripts import spec069_native_runs as driver\ndriver.main([])\n", "spec069_native_runs"),
                ("scripts/try_managed_settings.py", "run_process([], {})\n", "run_process"),
                ("scripts/try_managed_settings.py", "subprocess.run([sys.executable, '-m', 'scripts.spec080_heldout_runs', '--real'])\n",
                 "spec080_heldout_runs"),
                ("scripts/try_managed_settings.py", "subprocess.run(['agent-braid', 'lightning', 'run'])\n", "lightning"),
                ("install.sh", "python3 -m scripts.spec080_heldout_runs --real\n", "spec080_heldout_runs")):
            with self.subTest(path=path, text=text):
                self.assertEqual(launcher_names(path, read[path] + "\n" + text), LAUNCHER_NAMES.get(path, set()) | {name})

    def test_the_review_scripts_are_pinned(self) -> None:
        self.assertEqual(set(REVIEWS), launch.REVIEWS)
        for path, record in {**REVIEWS, **RESUME}.items():
            with self.subTest(path=path):
                self.assertIn(hashlib.sha256((ROOT / path).read_bytes()).hexdigest(), (ROOT / record).read_text(encoding="utf-8"))

    def test_a_wrapped_launcher_refuses_a_direct_start_or_is_pinned(self) -> None:
        for path in sorted(WRAPPED - {PACKAGED}):
            data = (ROOT / path).read_bytes()
            with self.subTest(path=path):
                if path in PINNED:
                    self.assertIn(hashlib.sha256(data).hexdigest(), (ROOT / PINNED[path]).read_text(encoding="utf-8"))
                else:
                    self.assertRegex(data.decode(), r"\n +require\(")
        self.assertTrue(hashlib.sha256((ROOT / "scripts/spec069_native_runs.py").read_bytes()).hexdigest().startswith(NATIVE_RUNS_SHA256))

    def test_a_helper_calls_no_start_function(self) -> None:
        for path in next(iter(NO_SESSION.values())):
            with self.subTest(path=path):
                self.assertIsNone(START_NAMES.search((ROOT / path).read_text(encoding="utf-8")))


class RefusedTests(LedgerCase):
    """A direct start ends before any host, for the launchers that are not pinned and for the ones that refuse."""

    def direct(self, *command: str) -> subprocess.CompletedProcess:
        environment = {"PATH": "/usr/bin:/bin", "HOME": str(self.base), "PYTHONPATH": str(ROOT)}
        return subprocess.run(command, cwd=self.base, env=environment, capture_output=True, text=True, timeout=60)

    def test_without_the_wrapper_a_launcher_ends_before_its_first_session(self) -> None:
        run = ("run", "--run-id", "x")
        skills = ("--co-skills-dir", "none")
        for name, *arguments in (("har_codex_capture",), ("pi_host_capture", "--pi", "/nonexistent"), ("spec069_host_probe",),
                                 ("spec071_real_baseline",), ("spec072_development_arms", "--execute"),
                                 ("spec080_codex_offline_check", "--codex-bin", "x", "--work-dir", "x", "--output", "x"),
                                 ("spec090_pilot_run", *run), ("spec090_gate_a_run", *run, "--task", "T022", "--quota-remaining", "1"),
                                 ("spec091_pilot_run", *run, *skills, "--task", "T008"), ("spec091_factorial_run", *run, *skills),
                                 ("spec091_screening_run", *run, *skills)):
            with self.subTest(name=name):
                done = self.direct(sys.executable, "-m", f"scripts.{name}", *arguments)
                self.assertEqual(done.returncode, EXIT_REFUSED, done.stderr)
                self.assertEqual(json.loads(done.stderr.splitlines()[-1])["refused"], "ledger-needed")

    def test_the_heldout_arms_end_too(self) -> None:
        from scripts import spec072_heldout as heldout  # its --execute needs run stores first, so they are replaced here
        with mock.patch.object(heldout, "resolve_arms", return_value={}), mock.patch.object(heldout, "plan", return_value={}), \
                contextlib.redirect_stdout(io.StringIO()), self.refused("ledger-needed"):
            heldout.main(["--execute", "--home", str(self.base), "--model", heldout.check_development(ROOT)["pinnedModel"]])

    def test_the_shell_launchers_and_the_lab_script(self) -> None:
        for mode in ("probe", "run"):
            done = self.direct("/bin/bash", str(ROOT / "scripts/spec080_t010_run.sh"), mode)
            self.assertEqual(done.returncode, 2)
            self.assertIn("reserves no session in the ledger", done.stderr)
        done = self.direct(sys.executable, str(ROOT / "scripts/har_t009_lab.py"), "--commit", "x")
        self.assertEqual(done.returncode, 1)
        self.assertIn("reserves no session", done.stderr)
        text = (ROOT / "scripts/har_otel_h1_launch.sh").read_text(encoding="utf-8")  # it needs root to get there
        self.assertRegex(text, r'\n    run\)\n +#[^\n]*\n +stop "run is refused')

    def test_the_closed_cohorts(self) -> None:
        with mock.patch.object(sys, "path", [str(ROOT / "scripts"), *sys.path]):
            import har_t008_unit as t008
            import har_t014_cohort as t014
        issued, now = types.SimpleNamespace(expires_at=2**40), datetime.now(timezone.utc)
        for reason, check in (("outside-founder-window", lambda: t008.check_window(now, issued)),
                              ("terms-invalid", lambda: t014.parse_terms(t014.pinned(t014.TERMS, t014.TERMS_SHA256, "terms")))):
            with self.subTest(reason=reason), self.assertRaises(t008.t9.AttemptRefused) as caught:
                check()
            self.assertEqual(caught.exception.reasons, [reason])

    def test_the_second_cycle_has_no_authorization_record(self) -> None:
        from scripts import spec080_cycle2 as cycle2
        evidence = ROOT / cycle2.EVIDENCE
        records = [path.relative_to(ROOT).as_posix() for path in evidence.rglob("*.json")]
        self.assertTrue(records)
        self.assertEqual([path for path in records if cycle2.AUTHORIZATION.fullmatch(path)], [])


if __name__ == "__main__":
    unittest.main()
