# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-086 T018 lab launch path (``scripts/har_otel_h1_launch.sh``) and its owner install
(``scripts/har_otel_h1_install.sh``): siblings of the reviewed SPEC-048 T008 pair, with a closed code delta.

Nothing native runs here: every case stops before ``launchctl``, ``sudo``, the driver or ``claude``. The shared helper
functions must stay byte-identical to the T008 (and T009) ones, the code lines of the entry half and of the installer
must equal the T008 ones after a fixed list of substitutions, and the T008, T009 and T014 scripts must not move.
These tests never run as root.
"""
from hashlib import sha256
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest

from tests.test_har_t008_launch import BASH, PLACEHOLDER, PINS, functions, render
from tests.test_har_t014_launch import code, substituted

ROOT = Path(__file__).resolve().parents[1]
LAUNCHER = ROOT / "scripts" / "har_otel_h1_launch.sh"
INSTALLER = ROOT / "scripts" / "har_otel_h1_install.sh"
T008_LAUNCHER = ROOT / "scripts" / "har_t008_launch.sh"
T008_INSTALLER = ROOT / "scripts" / "har_t008_install.sh"
T009_LAUNCHER = ROOT / "scripts" / "har_t009_launch.sh"
SHARED = ("root_owned", "auth_status", "prepare_pub", "publish", "no_token")
# the scripts T018 must leave alone (sha256 at origin/develop f09e0589; har_t009_attempt.py as fixed on 2026-12-22,
# specs/082-harness-task-qa-infra-controls/evidence/reference-fixes-20261222.json)
UNTOUCHED = {
    "scripts/har_t008_launch.sh": "5c41e9f43aca5d60a5dd9075b294423ad6ffab70d17fbe7faf4b1c62b5d9efe4",
    "scripts/har_t008_install.sh": "4579856782d2a20bb668041c3c60d020c81b81af118b29de55d9013b860705e0",
    "scripts/har_t008_unit.py": "8695a2bbfb071b6109f80dfa96ff3ed59f18cfb47e04332247b69db0860c1599",
    "scripts/har_t009_launch.sh": "b14933019be52e029a6754ce99277f502b626141462129ea9e6a876f4d29f4a4",
    "scripts/har_t009_attempt.py": "3e501b50c9975c7e22be835014424edbedc734ab67f8fe27dc6834a25f32dcd2",
    "scripts/har_t014_cohort.py": "995c72778e329e1479613a2091a9f777b7eeed87aa45a190377ea7f3e9ff6d85",
    "scripts/har_otel_capture.py": "9b839ca5f65a72409fdb544e6cc2a0b70bf32cf445025406c3b57ff5e531f351",
    "scripts/har_otel_h1.py": "28ccf91d6e1657b49658bc992cba563b4796b15e8f7b6eab80cff514ef51ace0",
}
ENTRY_DELTA = (
    ("har_t008_install.sh", "har_otel_h1_install.sh"), ("t008-launch.sh", "h1-launch.sh"),
    ("usage: h1-launch.sh check|run ATTEMPT", "usage: h1-launch.sh check|run|export ATTEMPT"),
    ("mode must be check or run", "mode must be check, run or export"),
    ("ATTEMPT must match t008-YYYYMMDDx", "ATTEMPT must match h1-YYYYMMDDx"),
    ("(T008 or T009)", "(T008, T009, T014 or H1)"),
)
OLD_RULE = ('printf \'%s ALL=(root) NOPASSWD: %s\\n\' "$OPERATOR_ACCOUNT" "$LAUNCHER check t008-[0-9][0-9][0-9][0-9]'
            '[0-9][0-9][0-9][0-9][a-z]" | sudo tee "$RULE.new" > /dev/null')
NEW_RULE = ('printf \'%s ALL=(root) NOPASSWD: %s, %s\\n\' "$OPERATOR_ACCOUNT" \\\n'
            '  "$LAUNCHER check h1-[0-9][0-9][0-9][0-9][0-9][0-9][0-9][0-9][a-z]" '
            '"$LAUNCHER export h1-[0-9][0-9][0-9][0-9][0-9][0-9][0-9][0-9][a-z]" | sudo tee "$RULE.new" > /dev/null')
INSTALLER_DELTA = (
    (OLD_RULE, NEW_RULE),
    ("only 'check' without a password", "only 'check' and 'export' without a password"),
    ("har_t008_launch.sh", "har_otel_h1_launch.sh"), ("t008-launch.sh", "h1-launch.sh"),
    ("t008-install", "h1-install"), ("braid-t008", "braid-h1"),
    ("a T008 or T009 lab step", "a T008, T009, T014 or H1 lab step"),
    ("grep -E 't00[89]-launch'", "grep -E '(t00[89]|t014|h1)-launch'"),
)


def entry(text: str) -> str:
    return text[text.index("# --- entry"):]


class DeltaTests(unittest.TestCase):
    def test_shared_helpers_are_byte_identical(self):
        ours, t008 = functions(LAUNCHER, *SHARED), functions(T008_LAUNCHER, *SHARED)
        for name in SHARED:
            self.assertEqual(ours[name], t008[name], name)
        self.assertEqual(functions(LAUNCHER, "publish_tree"), functions(T009_LAUNCHER, "publish_tree"))
        self.assertEqual(functions(LAUNCHER, "check_pins")["check_pins"],
                         substituted(functions(T008_LAUNCHER, "check_pins")["check_pins"], ENTRY_DELTA))
        for line in ("stop() { printf 'STOP: %s\\n' \"$1\" >&2; exit 2; }",):
            self.assertIn(line, LAUNCHER.read_text())
            self.assertIn(line, T008_LAUNCHER.read_text())

    def test_root_half_is_t008s_after_substitution(self):
        self.assertEqual(code(entry(LAUNCHER.read_text())), code(substituted(entry(T008_LAUNCHER.read_text()),
                                                                             ENTRY_DELTA)))

    def test_the_installer_is_the_t008_installer_with_the_reviewed_delta_only(self):
        self.assertEqual(code(INSTALLER.read_text()), code(substituted(T008_INSTALLER.read_text(), INSTALLER_DELTA)))

    def test_same_lab_lock_and_h1_publish_directory(self):
        text = LAUNCHER.read_text()
        self.assertRegex(text, re.compile(r"^LOCK=\$BRAID/\.t009-launch\.lock", re.M))
        self.assertIn("PUB=/Users/Shared/braid-h1-lab", text)
        self.assertIn("INSTALLED=$BRAID/h1-launch.sh", text)
        self.assertIn("valid_attempt() { [[ \"$1\" =~ ^h1-[0-9]{8}[a-z]$ ]]; }", text)
        self.assertIn('valid_mode() { case "$1" in check|run|export) return 0 ;; *) return 1 ;; esac; }', text)
        self.assertNotIn("t008", "\n".join(code(text)))
        self.assertNotIn("t014", "\n".join(code(text)))

    def test_it_runs_the_h1_driver_from_the_root_owned_code_copy(self):
        text = LAUNCHER.read_text()
        self.assertIn("local driver=$BRAID/repo-$short/scripts/har_otel_h1_run.py", text)
        self.assertIn("local capture=$BRAID/repo-$short/scripts/har_otel_capture.py", text)
        self.assertIn('root_owned "$driver"', text)
        self.assertIn('root_owned "$capture"', text)
        t008 = T008_LAUNCHER.read_text()
        for line in ('local cfg=$LAB_HOME/t009/config', 'local claude=$BRAID/claude-2.1.292',
                     '--config-dir "$cfg" --run-root "$LAB_HOME/t009/run"',
                     '--arena-parent "$LAB_HOME/t009/arena"'):
            self.assertIn(line, text)
            self.assertIn(line, t008)
        for flag in ('--operator-account "$OPERATOR_ACCOUNT"', '--claude "$claude" --claude-sha256 "$CLAUDE_SHA256"',
                     '--interpreter "$py" --interpreter-sha256 "$PYTHON_SHA256"',
                     '--interpreter-root "$BRAID/python312" --sandbox-exec-sha256 "$SANDBOX_EXEC_SHA256"'):
            self.assertIn(flag, text)
        self.assertIn('--lab-root "$work/lab/$attempt" --commit "$COMMIT"', text)
        self.assertNotIn("--founder-go", text)

    def test_the_driver_starts_with_the_pinned_interpreter_isolated(self):
        text = LAUNCHER.read_text()
        self.assertIn('local run=("$py" -B -I -u "$driver" "${args[@]}")', text)
        self.assertIn('"$py" -B -I "$capture" --lab-root', text)
        self.assertIn("local py=$BRAID/python312/bin/python3.12", text)
        self.assertNotIn("python3 -u", text)

    def test_the_run_mode_orders_label_check_banner_trap_and_transcript(self):
        text = LAUNCHER.read_text()
        label = text.index("label used")
        banner = text.index("== H1 RUN $attempt (20 serial Haiku attempts)")
        trap = text.index("trap ':' INT")
        driver = text.index('"${run[@]}" --scratch-root "$scratch" 2>&1 | (trap \'\' INT; exec tee')
        self.assertLess(label, banner)
        self.assertLess(banner, trap)
        self.assertLess(trap, driver)
        self.assertIn('[ -t 0 ] || stop "run needs your terminal', text)
        self.assertIn("the orchestrator supplies the usage readings", text)

    def test_the_t008_t009_and_t014_scripts_are_untouched(self):
        for name, expected in UNTOUCHED.items():
            with self.subTest(name=name):
                self.assertEqual(sha256((ROOT / name).read_bytes()).hexdigest(), expected)

    def test_the_wrapper_is_gone(self):
        self.assertFalse((ROOT / "scripts" / "har_otel_h1_run.sh").exists())

    def test_the_rule_allows_check_and_export_only(self):
        text = INSTALLER.read_text()
        self.assertIn("RULE=/etc/sudoers.d/braid-h1", text)
        self.assertIn('"$LAUNCHER check h1-[0-9][0-9][0-9][0-9][0-9][0-9][0-9][0-9][a-z]"', text)
        self.assertIn('"$LAUNCHER export h1-[0-9][0-9][0-9][0-9][0-9][0-9][0-9][0-9][a-z]"', text)
        self.assertNotIn("run h1", text)
        self.assertNotIn("check *", text)
        self.assertNotIn("export *", text)
        self.assertFalse([line for line in code(text) if "braid-t008" in line or "braid-t009" in line
                          or "braid-t014" in line])
        self.assertIn('cat-file -e "$COMMIT:scripts/har_otel_h1_launch.sh"', text)


@unittest.skipIf(os.geteuid() == 0, "the launcher must never get past its root check in a test")
class LauncherTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="braid-h1-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def run_launcher(self, *args, script=LAUNCHER):
        return subprocess.run([BASH, str(script), *args], capture_output=True, text=True, timeout=30,
                              env={"PATH": "/usr/bin:/bin"}, cwd=self.tmp)

    def installed(self, **pins) -> Path:
        return render(LAUNCHER, self.tmp / "h1-launch.sh", **pins)

    def refused(self, result, text):
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("STOP:", result.stderr)
        self.assertIn(text, result.stderr)
        self.assertNotIn("==", result.stdout)

    def test_the_templates_parse(self):
        for script in (LAUNCHER, INSTALLER):
            done = subprocess.run([BASH, "-n", str(script)], capture_output=True, text=True, timeout=30)
            self.assertEqual(done.returncode, 0, done.stderr)

    def test_usage_mode_and_label_are_validated_first(self):
        self.refused(self.run_launcher(), "usage: h1-launch.sh check|run|export ATTEMPT")
        self.refused(self.run_launcher("diag", "h1-20261220a"), "mode must be check, run or export")
        for attempt in ("t008-20261220a", "t014-20261220a", "h1-2026122a", "h1-20261220ab", "H1-20261220a",
                        "h1-20261220a;id", "../h1-20261220a", "$(id)", ""):
            with self.subTest(attempt=attempt):
                self.refused(self.run_launcher("check", attempt), "ATTEMPT must match h1-YYYYMMDDx")
        self.refused(self.run_launcher("__lab", "h1-20261220a"), "internal entry misused")

    def test_the_uninstalled_template_and_malformed_pins_refuse(self):
        for mode in ("check", "run", "export"):
            self.refused(self.run_launcher(mode, "h1-20261220a"), "har_otel_h1_install.sh")
        for pins in (dict(COMMIT="0" * 39), dict(CLAUDE_SHA256="A" * 64), dict(OPERATOR_ACCOUNT="braidlab")):
            with self.subTest(pins=pins):
                self.refused(self.run_launcher("check", "h1-20261220a", script=self.installed(**pins)),
                             "pins not installed")

    def test_an_installed_copy_still_needs_root_and_the_lab_half_only_the_lab_account(self):
        script = self.installed()
        self.assertNotRegex(script.read_text(), PLACEHOLDER)
        for mode in ("check", "run", "export"):
            self.refused(self.run_launcher(mode, "h1-20261220a", script=script), "run it with sudo")
        self.refused(self.run_launcher("__lab", "check", "h1-20261220a", script=script), "only as braidlab")
        self.refused(self.run_launcher("__lab", "export", "h1-20261220a", script=script), "only as braidlab")
        self.refused(self.run_launcher("__lab", "run", "t008-20261220a", script=script), "internal entry misused")
        self.refused(self.run_launcher("__lab", "diag", "h1-20261220a", script=script), "internal entry misused")


@unittest.skipIf(os.geteuid() == 0, "run as an ordinary account")
@unittest.skipUnless(sys.platform == "darwin", "prepare_pub uses BSD stat(1); the launcher only runs on macOS")
class ExportTests(unittest.TestCase):
    """The ``export_records`` function of the lab half, run in a temporary directory with a fake interpreter."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="braid-h1-export-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.pub = self.tmp / "pub"
        self.work = self.tmp / "work"
        (self.work / "lab" / "h1-20261220a").mkdir(parents=True)
        (self.work / "redacted").mkdir()
        self.cfg = self.tmp / "cfg"
        self.cfg.mkdir()
        (self.cfg / "oauth-token").write_text("SECRET-TOKEN-0123456789")
        self.fake = self.tmp / "fake-python"
        # stands in for the interpreter: `fake -B -I CAPTURE --lab-root LAB --out OUT` writes two private records
        self.fake.write_text(
            "#!/bin/bash\n"
            'while [ "$#" -gt 0 ]; do [ "$1" = --out ] && out=$2; shift; done\n'
            'mkdir -m 700 "$out" && printf %s "${FAKE_CONTENT:-ok}" > "$out/observation-a.json" '
            '&& chmod 600 "$out/observation-a.json" && printf %s "{}" > "$out/manifest.json" '
            '&& chmod 600 "$out/manifest.json"\n'
            'echo \'{"refused": {}}\'\n'
            'exit "${FAKE_EXIT:-0}"\n')
        os.chmod(self.fake, 0o755)

    def shell(self, body: str, **env):
        script = ("set -u -o pipefail\nstop() { printf 'STOP: %s\\n' \"$1\" >&2; exit 2; }\n"
                  f"PUB={self.pub}\n"
                  + "".join(functions(LAUNCHER, "prepare_pub", "publish", "publish_tree", "no_token",
                                     "export_records").values()) + body)
        return subprocess.run([BASH, "-c", script], capture_output=True, text=True, timeout=30,
                              env={"PATH": "/usr/bin:/bin", **env}, cwd=self.tmp)

    def export(self, attempt="h1-20261220a", **env):
        return self.shell(f"prepare_pub\nexport_records {attempt} {self.work} {self.cfg} {self.fake} /x/capture.py\n",
                          **env)

    def test_export_publishes_a_fresh_world_readable_tree_after_the_token_screen(self):
        done = self.export()
        self.assertEqual(done.returncode, 0, done.stderr)
        tree = self.pub / "records-h1-20261220a"
        self.assertEqual(sorted(p.name for p in tree.iterdir()), ["manifest.json", "observation-a.json"])
        for path in tree.iterdir():
            self.assertTrue(stat.S_IMODE(path.stat().st_mode) & 0o004, path)
        self.assertTrue((self.pub / "export-h1-20261220a.json").is_file())
        self.assertEqual(sorted(p.name for p in self.pub.iterdir()),
                         ["export-h1-20261220a.json", "records-h1-20261220a"])  # no temporary leftovers

    def test_a_record_holding_the_token_is_refused_and_nothing_is_published(self):
        done = self.export(FAKE_CONTENT="x SECRET-TOKEN-0123456789 y")
        self.assertEqual(done.returncode, 2, done.stderr)
        self.assertIn("holds a credential", done.stderr)
        self.assertFalse((self.pub / "records-h1-20261220a").exists())

    def test_a_nonzero_capture_exit_publishes_no_records(self):
        done = self.export(FAKE_EXIT="2")
        self.assertEqual(done.returncode, 2, done.stderr)
        self.assertFalse((self.pub / "records-h1-20261220a").exists())

    def test_a_missing_lab_root_and_an_earlier_export_refuse(self):
        shutil.rmtree(self.work / "lab" / "h1-20261220a")
        done = self.export()
        self.assertEqual(done.returncode, 2)
        self.assertIn("no laboratory root for h1-20261220a", done.stderr)
        (self.work / "lab" / "h1-20261220a").mkdir()
        (self.work / "redacted" / "h1-20261220a").mkdir()
        done = self.export()
        self.assertEqual(done.returncode, 2)
        self.assertIn("already exported", done.stderr)

    def test_a_symlink_in_the_redacted_tree_is_refused(self):
        self.fake.write_text(self.fake.read_text().replace(
            "&& chmod 600 \"$out/manifest.json\"", "&& chmod 600 \"$out/manifest.json\" && ln -s /x \"$out/link\""))
        done = self.export()
        self.assertEqual(done.returncode, 2, done.stderr)
        self.assertFalse((self.pub / "records-h1-20261220a").exists())


@unittest.skipIf(os.geteuid() == 0, "run as an ordinary account")
class LabHalfGuardTests(unittest.TestCase):
    """``clear_stale_request`` (run mode) and ``code_copy_clean`` (export mode), extracted and run in a temp dir."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="braid-h1-guard-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.pub = self.tmp / "pub"
        self.pub.mkdir()

    def shell(self, names, body):
        script = ("set -u -o pipefail\nstop() { printf 'STOP: %s\\n' \"$1\" >&2; exit 2; }\n"
                  f"PUB={self.pub}\n" + "".join(functions(LAUNCHER, *names).values()) + body)
        return subprocess.run([BASH, "-c", script], capture_output=True, text=True, timeout=30,
                              env={"PATH": "/usr/bin:/bin"}, cwd=self.tmp)

    def test_a_stale_request_is_removed_before_the_driver_and_the_run_orders_it_so(self):
        (self.pub / "request.json").write_text("{}")
        done = self.shell(("clear_stale_request",), "clear_stale_request\n")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertFalse((self.pub / "request.json").exists())
        done = self.shell(("clear_stale_request",), "clear_stale_request\n")  # nothing to remove: fine
        self.assertEqual(done.returncode, 0, done.stderr)
        text = LAUNCHER.read_text()
        self.assertLess(text.index("\n      clear_stale_request\n"), text.index("== H1 RUN $attempt"))
        self.assertIn("starts `watch` after", text)  # the orchestrator's `watch` numbering

    def test_a_symlink_or_a_non_regular_request_refuses_and_nothing_is_followed(self):
        target = self.tmp / "target"
        target.write_text("keep")
        (self.pub / "request.json").symlink_to(target)
        done = self.shell(("clear_stale_request",), "clear_stale_request\n")
        self.assertEqual(done.returncode, 2, done.stderr)
        self.assertIn("is not a regular file", done.stderr)
        self.assertEqual(target.read_text(), "keep")
        self.assertTrue((self.pub / "request.json").is_symlink())
        (self.pub / "request.json").unlink()
        (self.pub / "request.json").mkdir()
        done = self.shell(("clear_stale_request",), "clear_stale_request\n")
        self.assertEqual(done.returncode, 2, done.stderr)

    def test_the_code_copy_must_be_owned_by_root_and_closed(self):
        copy = self.tmp / "repo-abc1234"
        (copy / "scripts").mkdir(parents=True)
        (copy / "scripts" / "x.py").write_text("x")
        me = subprocess.run(["/usr/bin/id", "-un"], capture_output=True, text=True).stdout.strip()
        # nothing here is owned by root, so with root as the owner every entry is reported
        done = self.shell(("code_copy_clean",), f'code_copy_clean "{copy}" root || stop "code copy is not root-owned"\n')
        self.assertEqual((done.returncode, "code copy is not root-owned" in done.stderr), (2, True), done.stderr)
        done = self.shell(("code_copy_clean",), f'code_copy_clean "{copy}" {me} || stop "code copy is not root-owned"\n')
        self.assertEqual(done.returncode, 0, done.stderr)
        for mode in ("g+w", "o+w"):
            with self.subTest(mode=mode):
                os.chmod(copy / "scripts" / "x.py", 0o600)
                subprocess.run(["/bin/chmod", mode, str(copy / "scripts" / "x.py")], check=True)
                done = self.shell(("code_copy_clean",), f'code_copy_clean "{copy}" {me} || stop "code copy is not root-owned"\n')
                self.assertEqual(done.returncode, 2, done.stderr)
        # a find that errors (unreadable subdirectory) or a directory that is not there is never "clean"
        closed = copy / "scripts" / "closed"
        closed.mkdir()
        (closed / "y.py").write_text("y")
        self.addCleanup(os.chmod, closed, 0o700)
        os.chmod(closed, 0o000)
        done = self.shell(("code_copy_clean",), f'code_copy_clean "{copy}" {me} || stop "code copy is not root-owned"\n')
        self.assertEqual(done.returncode, 2, done.stderr)
        os.chmod(closed, 0o700)
        done = self.shell(("code_copy_clean",), f'code_copy_clean "{self.tmp / "absent"}" {me} || stop "code copy is not root-owned"\n')
        self.assertEqual(done.returncode, 2, done.stderr)
        text = LAUNCHER.read_text()
        self.assertIn('code_copy_clean "$BRAID/repo-$short" root || stop "code copy is not root-owned"', text)
        self.assertLess(text.index("code_copy_clean \"$BRAID/repo-$short\" root"), text.index("export_records \"$attempt\""))


@unittest.skipIf(os.geteuid() == 0, "run as an ordinary account")
class InstallerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="braid-h1-install-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        fake = self.tmp / "bin"
        fake.mkdir()
        self.log = self.tmp / "sudo.log"
        for tool in ("sudo", "git"):
            (fake / tool).write_text(f"#!/bin/sh\necho \"{tool} $*\" >> {self.log}\nexit 0\n")
            os.chmod(fake / tool, 0o755)
        self.path = f"{fake}:/usr/bin:/bin"
        self.user = subprocess.run(["id", "-un"], capture_output=True, text=True).stdout.strip()

    def install(self, *args, **pins):
        script = render(INSTALLER, self.tmp / "h1-install.sh", **pins)
        return subprocess.run([BASH, str(script), *args], capture_output=True, text=True, timeout=30,
                              env={"PATH": self.path, "HOME": str(self.tmp)}, cwd=self.tmp)

    def stopped_before_sudo(self, done, text):
        self.assertNotEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn(text, done.stderr)
        self.assertFalse(self.log.exists(), self.log.read_text() if self.log.exists() else "")

    def test_bad_pins_another_account_or_the_unpinned_lab_stop_before_any_sudo(self):
        self.stopped_before_sudo(subprocess.run([BASH, str(INSTALLER)], capture_output=True, text=True, timeout=30,
                                                env={"PATH": self.path}, cwd=self.tmp), "COMMIT is not rendered")
        self.stopped_before_sudo(self.install(COMMIT="0" * 39), "COMMIT")
        other = "someoneelse" if self.user != "someoneelse" else "nobodyhere"
        self.stopped_before_sudo(self.install(OPERATOR_ACCOUNT=other), "rendered for")
        if re.fullmatch(r"[a-z_][a-z0-9_-]{0,31}", self.user) and self.user != "braidlab":
            self.stopped_before_sudo(self.install("x", OPERATOR_ACCOUNT=self.user), "usage: bash h1-install.sh")
            self.stopped_before_sudo(self.install(OPERATOR_ACCOUNT=self.user), "does not match its pin")

    def test_the_installer_renders_the_h1_launcher_exactly(self):
        script = render(INSTALLER, self.tmp / "h1-install.sh").read_text()
        start = script.index('sed -e "s/[@]COMMIT[@]/')
        end = script.index('\\\n  | sudo tee "$STAGE/h1-launch.sh"', start)
        command = script[start:end].replace("\\\n", " ") + '< "$1"'
        pins = {"COMMIT": "1" * 40, "CLAUDE_SHA256": "2" * 64, "PYTHON_SHA256": "3" * 64,
                "SANDBOX_EXEC_SHA256": "4" * 64, "OPERATOR_ACCOUNT": "owner"}
        ours = subprocess.run([BASH, "-c", command, "sh", str(LAUNCHER)], capture_output=True, text=True,
                              timeout=30, env={"PATH": "/usr/bin:/bin", **pins})
        self.assertEqual(ours.returncode, 0, ours.stderr)
        self.assertEqual(ours.stdout, render(LAUNCHER, self.tmp / "expected.sh", **pins).read_text())
        self.assertEqual(set(PINS), set(pins))

    def test_the_commit_must_contain_the_h1_launcher(self):
        self.assertIn('fresh_git cat-file -e "$COMMIT:scripts/har_otel_h1_launch.sh" 2>/dev/null '
                      '|| stop "$COMMIT has no har_otel_h1_launch.sh"', INSTALLER.read_text())


if __name__ == "__main__":
    unittest.main()
