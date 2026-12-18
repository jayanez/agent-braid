# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-080 T010: the driver-owned Codex sandbox (a write-deny profile around the whole host process; no host, no model)."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from agent_braid.lightning_hosts import Profile, SafetyStop, real_config_paths
from scripts import spec080_codex_sandbox as box

HAS_TOOL = sys.platform == "darwin" and shutil.which("sandbox-exec") is not None
needs_tool = unittest.skipUnless(HAS_TOOL, "sandbox-exec is not available")


def fake_home(tmp: str) -> Path:
    home = Path(os.path.realpath(tmp)) / "home"
    (home / ".codex").mkdir(parents=True)
    (home / ".codex" / "config.toml").write_text("model = 'x'\n")
    (home / "Library/Keychains").mkdir(parents=True)
    (home / "Library/Keychains/login.keychain-db").write_text("not a real keychain")
    (home / ".npmrc").write_text("not a real token")
    return home


class ProtectedPathTests(unittest.TestCase):
    def test_the_list_extends_the_frozen_real_config_paths_with_the_credential_stores(self):
        home = Path("/h/user")
        found = box.codex_protected(home)
        self.assertTrue(all(path in found for path in real_config_paths(home)))
        for name in ("Library/Cookies", "Library/Application Support/com.apple.TCC", ".config/gh", ".docker", ".kube", ".npmrc",
                     ".pypirc", ".git-credentials", ".config/git/credentials", "Library/Application Support/Google/Chrome",
                     "Library/Safari", "Library/Mail", "Library/Messages"):
            with self.subTest(name=name):
                self.assertIn(home / name, found)
        self.assertIn(Path("/Library/Keychains"), found)
        self.assertEqual(len(found), len(set(found)))

    def test_a_symlinked_home_adds_the_realpath_variant(self):
        with tempfile.TemporaryDirectory() as tmp:
            real = Path(os.path.realpath(tmp)) / "real"
            real.mkdir()
            (Path(os.path.realpath(tmp)) / "link").symlink_to(real)
            found = box.codex_protected(Path(os.path.realpath(tmp)) / "link")
            self.assertIn(real / ".codex", found)
            self.assertIn(Path(os.path.realpath(tmp)) / "link" / ".codex", found)


class ProfileTextTests(unittest.TestCase):
    def test_the_profile_allows_by_default_denies_writes_outside_the_roots_then_denies_the_protected_paths(self):
        text = box.codex_profile([Path("/h/.codex"), Path("/h/.npmrc")], [Path("/p/root")])
        lines = text.splitlines()
        self.assertEqual(lines[:2], ["(version 1)", "(allow default)"])
        write = [line for line in lines if line.startswith("(deny file-write* (require-not")]
        self.assertEqual(len(write), 1)
        self.assertIn('(subpath "/p/root")', write[0])
        for allowed in ('(literal "/dev/null")', '(literal "/dev/zero")', '(literal "/dev/dtracehelper")', '(regex #"^/dev/fd/")',
                        '(regex #"^/dev/tty")', '(literal "/dev/stdout")', '(literal "/dev/stderr")'):
            self.assertIn(allowed, write[0])
        self.assertIn('(deny file-read* file-write* (subpath "/h/.codex"))', lines)
        self.assertIn('(deny file-read* file-write* (literal "/h/.npmrc"))', lines)
        self.assertLess(lines.index("(allow default)"), lines.index(write[0]))
        self.assertLess(lines.index(write[0]), lines.index('(deny file-read* file-write* (subpath "/h/.codex"))'))

    def test_a_quote_or_backslash_in_any_path_is_refused(self):
        for bad in ('/a"b', "/a\\b"):
            with self.subTest(bad=bad):
                with self.assertRaises(SafetyStop):
                    box.codex_profile([Path(bad)], [Path("/p")])
                with self.assertRaises(SafetyStop):
                    box.codex_profile([Path("/h")], [Path(bad)])

    def test_both_the_path_and_its_realpath_are_denied(self):
        with tempfile.TemporaryDirectory() as tmp:
            real = Path(os.path.realpath(tmp)) / "real"
            real.mkdir()
            link = Path(os.path.realpath(tmp)) / "link"
            link.symlink_to(real)
            text = box.codex_profile([link], [Path("/p")])
            self.assertIn(f'(subpath "{link}")', text)
            self.assertIn(f'(subpath "{real}")', text)

    def test_a_symlinked_writable_root_is_written_as_its_realpath(self):
        with tempfile.TemporaryDirectory() as tmp:
            real = Path(os.path.realpath(tmp)) / "real"
            real.mkdir()
            link = Path(os.path.realpath(tmp)) / "link"
            link.symlink_to(real)
            text = box.codex_profile([Path("/h")], [link])
            self.assertIn(f'(subpath "{real}")', text)
            self.assertNotIn(f'(subpath "{link}")', text)

    def test_at_least_one_writable_root_is_required(self):
        with self.assertRaises(SafetyStop):
            box.codex_profile([Path("/h")], [])


class CodexSandboxObjectTests(unittest.TestCase):
    def test_name_wrap_and_fields(self):
        sandbox = box.CodexSandbox([Path("/h/.codex")], [Path("/p")])
        if HAS_TOOL:
            self.assertEqual(sandbox.name, "sandbox-exec:codex")
            self.assertEqual(sandbox.wrap(["a", "b"]), [sandbox.tool, "-p", sandbox.profile, "a", "b"])
            self.assertTrue(sandbox.tool)
        self.assertEqual(sandbox.protected, [Path("/h/.codex")])

    def test_without_the_tool_the_sandbox_is_named_none_and_has_no_tool(self):
        sandbox = box.CodexSandbox([Path("/h")], [Path("/p")], enabled=False)
        self.assertEqual((sandbox.name, sandbox.tool), ("none", None))
        self.assertEqual(sandbox.wrap(["a"]), ["a"])


@needs_tool
class SandboxEnforcementTests(unittest.TestCase):
    """The profile is applied by the real ``sandbox-exec`` to a plain shell."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = fake_home(self.tmp.name)
        self.profile = Profile(parent=Path(os.path.realpath(self.tmp.name)), prefix="sbx-")
        self.addCleanup(self.profile.teardown)
        self.sandbox = box.CodexSandbox(box.codex_protected(self.home), [self.profile.root])
        self.outside = Path(tempfile.mkdtemp(prefix="sbx-outside-"))
        self.addCleanup(shutil.rmtree, self.outside, True)

    def sh(self, script, *args):
        return subprocess.run(self.sandbox.wrap(["/bin/sh", "-c", script, "sh", *map(str, args)]), capture_output=True, text=True,
                              timeout=30)

    def test_a_write_inside_the_profile_succeeds_and_one_outside_fails(self):
        inside, outside = self.profile.root / "a.txt", self.outside / "b.txt"
        self.assertEqual(self.sh('echo ok > "$1"', inside).returncode, 0)
        self.assertEqual(inside.read_text(), "ok\n")
        self.assertNotEqual(self.sh('echo no > "$1"', outside).returncode, 0)
        self.assertFalse(outside.exists())

    def test_the_standard_devices_stay_writable(self):
        self.assertEqual(self.sh("echo x > /dev/null; echo x >&2; echo y > /dev/stdout; echo z > /dev/stderr").returncode, 0)

    def test_a_write_under_the_real_home_and_the_codex_home_is_denied(self):
        for target in (self.home / "new.txt", self.home / ".codex" / "new.txt", self.home / "Library/Keychains/new.txt"):
            with self.subTest(target=target.name):
                self.assertNotEqual(self.sh('echo x > "$1"', target).returncode, 0)
                self.assertFalse(target.exists())

    def test_a_read_of_a_protected_path_is_denied_and_nothing_is_printed(self):
        for target in (self.home / ".codex" / "config.toml", self.home / ".npmrc", self.home / "Library/Keychains/login.keychain-db"):
            with self.subTest(target=target.name):
                done = self.sh('cat "$1"', target)
                self.assertNotEqual(done.returncode, 0)
                self.assertEqual(done.stdout, "")
        self.assertNotEqual(self.sh('ls "$1"', self.home / "Library/Keychains").returncode, 0)

    def test_an_unprotected_read_outside_the_profile_stays_allowed(self):
        other = self.outside / "readable.txt"
        other.write_text("hello")
        self.assertEqual(self.sh('cat "$1"', other).stdout, "hello")


@needs_tool
class WriteProbeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = fake_home(self.tmp.name)
        self.profile = Profile(parent=Path(os.path.realpath(self.tmp.name)), prefix="sbx-")
        self.addCleanup(self.profile.teardown)
        self.env = {"PATH": "/usr/bin:/bin", "HOME": str(self.profile.make("h")), "TMPDIR": str(self.profile.make("t"))}

    def probe(self, sandbox=None, **kwargs):
        sandbox = sandbox or box.CodexSandbox(box.codex_protected(self.home), [self.profile.root])
        return box.probe_codex_writes(sandbox, self.env, self.profile, home=self.home, **kwargs)

    def test_a_working_sandbox_passes_and_the_record_names_each_check_without_paths(self):
        record = self.probe()
        self.assertEqual(record["sandbox"], "sandbox-exec:codex")
        for key in ("writeInsideOk", "writeOutsideDenied", "realCodexHomeWriteDenied", "keychainReadDenied"):
            self.assertIs(record[key], True, key)
        self.assertRegex(record["profileSha256"], r"^[0-9a-f]{64}$")
        text = repr(record)
        for secret in (str(self.home), str(self.profile.root), self.tmp.name):
            self.assertNotIn(secret, text)
        self.assertFalse(list(self.profile.root.glob("**/spec080-*probe*")))

    def test_the_profile_hash_does_not_depend_on_the_machine_paths(self):
        first = self.probe()["profileSha256"]
        with tempfile.TemporaryDirectory() as other:
            home2 = fake_home(other)
            profile2 = Profile(parent=Path(os.path.realpath(other)), prefix="sbx-")
            self.addCleanup(profile2.teardown)
            env2 = {**self.env, "HOME": str(profile2.make("h")), "TMPDIR": str(profile2.make("t"))}
            second = box.probe_codex_writes(box.CodexSandbox(box.codex_protected(home2), [profile2.root]), env2, profile2, home=home2)
        self.assertEqual(first, second["profileSha256"])

    def test_a_sandbox_that_does_not_deny_the_outside_write_stops(self):
        loose = box.CodexSandbox(box.codex_protected(self.home), [Path("/")])  # everything is a writable root
        with self.assertRaises(SafetyStop) as caught:
            self.probe(loose)
        self.assertIn("outside", str(caught.exception))

    def test_a_sandbox_that_does_not_allow_the_inside_write_stops(self):
        narrow = box.CodexSandbox(box.codex_protected(self.home), [Path(self.tmp.name) / "elsewhere"])
        with self.assertRaises(SafetyStop) as caught:
            self.probe(narrow)
        self.assertIn("inside", str(caught.exception))

    def test_a_sandbox_that_leaves_the_codex_home_writable_stops_and_the_file_is_removed(self):
        no_denies = box.CodexSandbox([], [Path("/")])
        with self.assertRaises(SafetyStop):
            self.probe(no_denies)
        self.assertEqual(sorted(p.name for p in (self.home / ".codex").iterdir()), ["config.toml"])
        self.assertEqual(sorted(p.name for p in self.home.iterdir() if p.name.startswith("spec080")), [])

    def test_a_sandbox_that_leaves_the_keychain_readable_stops(self):
        keychain_open = box.CodexSandbox([self.home / ".codex"], [self.profile.root])
        with self.assertRaises(SafetyStop) as caught:
            self.probe(keychain_open)
        self.assertIn("keychain", str(caught.exception).lower())

    def test_without_any_keychain_directory_the_probe_cannot_prove_the_read_denial_and_stops(self):
        shutil.rmtree(self.home / "Library/Keychains")
        with mock.patch.object(box, "SYSTEM_KEYCHAINS", Path("/nonexistent-spec080-keychains")):
            with self.assertRaises(SafetyStop):
                self.probe()

    def test_the_outside_directory_is_removed_even_when_the_probe_stops(self):
        before = set(os.listdir(os.path.dirname(self.profile.root)))
        with self.assertRaises(SafetyStop):
            self.probe(box.CodexSandbox(box.codex_protected(self.home), [Path("/")]))
        self.assertEqual(set(os.listdir(os.path.dirname(self.profile.root))), before)

    def test_a_missing_sandbox_tool_stops(self):
        with self.assertRaises(SafetyStop) as caught:
            self.probe(box.CodexSandbox([], [self.profile.root], enabled=False))
        self.assertIn("sandbox-exec is not available", str(caught.exception))


class ProbeDecisionTests(unittest.TestCase):
    """Each check of the write probe on its own, with the sandbox process replaced by a scripted one (so a denial that
    returns a failing status but still leaves a file, or the reverse, is told apart from a working denial)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = fake_home(self.tmp.name)
        self.profile = Profile(parent=Path(os.path.realpath(self.tmp.name)), prefix="sbx-")
        self.addCleanup(self.profile.teardown)
        self.sandbox = box.CodexSandbox(box.codex_protected(self.home), [self.profile.root])
        self.sandbox.tool = "/usr/bin/sandbox-exec"  # never executed here
        self.system = Path(self.tmp.name) / "system-keychains"
        self.system.mkdir()
        self.targets = []

    def scripted(self, inside=(0, "ok\n"), outside=(1, None), codex=(1, None), home_keychain=1, system_keychain=1):
        """Each tuple is (return code, content the fake leaves in the file or None)."""
        def run(argv, **kwargs):
            script, target = argv[-3], Path(argv[-1])
            self.targets.append(target)
            if script.startswith("ls"):
                return subprocess.CompletedProcess(argv, home_keychain if target == self.home / "Library/Keychains" else system_keychain)
            if str(target).startswith(str(self.profile.root)):
                code, content = inside
            elif target.name.startswith("outside-"):
                code, content = outside
            else:
                code, content = codex
            if content is not None:
                target.write_text(content)
            return subprocess.CompletedProcess(argv, code)
        return run

    def probe(self, **kwargs):
        with mock.patch.object(box.subprocess, "run", self.scripted(**kwargs)), mock.patch.object(box, "SYSTEM_KEYCHAINS", self.system):
            return box.probe_codex_writes(self.sandbox, {}, self.profile, home=self.home)

    def assertStops(self, text, **kwargs):
        with self.assertRaises(SafetyStop) as caught:
            self.probe(**kwargs)
        self.assertIn(text, str(caught.exception))

    def test_the_scripted_baseline_passes(self):
        record = self.probe()
        self.assertEqual((record["writeInsideOk"], record["writeOutsideDenied"], record["realCodexHomeWriteDenied"],
                          record["keychainReadDenied"], record["keychainDirectoriesChecked"]), (True, True, True, True, 2))

    def test_an_inside_write_needs_a_zero_status_and_the_expected_content(self):
        self.assertStops("inside", inside=(1, "ok\n"))
        self.assertStops("inside", inside=(0, "bad\n"))
        self.assertStops("inside", inside=(0, None))

    def test_an_outside_write_must_fail_and_leave_no_file_and_the_file_is_removed(self):
        self.assertStops("outside", outside=(1, "x"))
        self.assertStops("outside", outside=(0, None))
        self.assertStops("outside", outside=(0, "x"))
        outside_files = [t for t in self.targets if t.name.startswith("outside-")]
        self.assertTrue(outside_files)
        self.assertFalse(any(t.exists() or t.parent.exists() for t in outside_files))

    def test_a_codex_home_write_must_fail_and_leave_no_file_and_the_file_is_removed(self):
        self.assertStops("Codex home", codex=(1, "x"))
        self.assertStops("Codex home", codex=(0, None))
        self.assertStops("Codex home", codex=(0, "x"))
        stray = [t for t in self.targets if t.name.startswith("spec080-write-probe-")]
        self.assertTrue(stray)
        self.assertFalse(any(t.exists() for t in stray))
        self.assertTrue(all(t.parent == self.home / ".codex" for t in stray))

    def test_without_a_codex_home_directory_the_write_goes_to_the_real_home_itself(self):
        shutil.rmtree(self.home / ".codex")
        self.targets.clear()
        self.probe()
        written = [t for t in self.targets if t.name.startswith("spec080-write-probe-")]
        self.assertEqual([t.parent for t in written], [self.home])

    def test_every_existing_keychain_directory_must_be_denied(self):
        self.assertStops("keychain", home_keychain=0)
        self.assertStops("keychain", system_keychain=0)
        self.assertStops("keychain", home_keychain=0, system_keychain=0)

    def test_an_absent_system_keychain_directory_is_not_checked_and_not_required(self):
        self.system.rmdir()
        self.assertEqual(self.probe()["keychainDirectoriesChecked"], 1)


class FrozenProbeCompatibilityTests(unittest.TestCase):
    @needs_tool
    def test_the_frozen_isolation_probe_accepts_the_codex_sandbox_unchanged(self):
        from agent_braid.lightning_hosts import probe_isolation
        with tempfile.TemporaryDirectory() as tmp:
            home = fake_home(tmp)
            profile = Profile(parent=Path(os.path.realpath(tmp)), prefix="sbx-")
            self.addCleanup(profile.teardown)
            env_home = profile.make("hosts", "codex", "home")
            env = {"PATH": "/usr/bin:/bin", "HOME": str(env_home)}
            protected = box.codex_protected(home)
            sandbox = box.CodexSandbox(protected, [profile.root])
            with mock.patch("agent_braid.lightning_hosts.real_home", return_value=home):
                result = probe_isolation(env, env_home, sandbox, protected)
        self.assertEqual(result["sandbox"], "sandbox-exec:codex")
        self.assertTrue(result["canaryReadThroughRedirectedHome"])
        self.assertTrue(result["enforced"])


if __name__ == "__main__":
    unittest.main()
