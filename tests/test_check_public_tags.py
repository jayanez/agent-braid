# SPDX-License-Identifier: AGPL-3.0-only
"""The three hosts of the qualification and the check of the public tags, with stand-ins for the hosts and a small product."""

from __future__ import annotations

import contextlib
import io
import json
import os
from pathlib import Path
import shutil
import sqlite3
import sys
import unittest
from unittest import mock

from agent_braid.plugin_package import inventory
from scripts import check_public_tags as public
from scripts import qualify_beta_candidate as module
from tests import test_qualify_beta_candidate as base

ROOT = Path(__file__).resolve().parents[1]
OLD, NEW = "0.1.0-alpha.9", "0.1.0-alpha.10"
HOSTS = {"claude-code": "claude", "codex": "codex", "opencode": "opencode"}


@unittest.skipIf(base.HERE is None, "no packaged runtime for this machine")
class HostCase(base.Case):
    def setUp(self) -> None:
        super().setUp()
        self.root, self.number = self.directory, 0
        # A program of this name in PATH must never start.
        trap = self.folder("path")
        for name in HOSTS.values():
            (trap / name).write_text(f"#!/bin/sh\ntouch {self.root}/started-from-path\n")
            (trap / name).chmod(0o755)
        patch = mock.patch.dict(os.environ, {"PATH": f"{trap}:{os.environ['PATH']}", "OPENAI_API_KEY": "x", "CODEX_HOME": "/nonexistent",
                                             "OPENCODE_CONFIG": "/nonexistent", "XDG_DATA_HOME": "/nonexistent"})
        patch.start()
        self.addCleanup(patch.stop)
        self.addCleanup(lambda: self.assertFalse((self.root / "started-from-path").exists()))
        self.addCleanup(lambda: self.assertFalse([line for line in module.processes().values() if str(self.root) in line]))

    def build(self, version: str, harm: str = "") -> Path:
        """The files of a tag, as far as the check reads them."""
        build = self.folder(f"build-{version}")
        plugin = module.plugin_of(build)
        for path, value in (("provenance.json", {"version": version, "sourceDirty": False, "sourceCommit": "c", "correspondingSource": {
                                "url": "https://example.invalid/x", "sha256": "0" * 64}}),
                            ("plugin.json", {"version": version}), ("package.json", {"version": version}),
                            (".claude-plugin/plugin.json", {"version": version}), (f"runtime/{base.HERE}/bin/python3.12", ""),
                            ("skills/setup/SKILL.md", ""), ("../../.claude-plugin/marketplace.json", {"plugins": [{"version": version}]})):
            target = Path(os.path.normpath(plugin / path))
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(json.dumps(value))
        base.product(plugin, version, harm)
        # The installer reads the inventory in the layout of the builder.
        (plugin / "package-inventory.json").write_text(json.dumps(
            {"schema": "agent-braid-plugin-package/v1", "version": version, "files": inventory(plugin)}, sort_keys=True, indent=2) + "\n")
        return build

    def program(self, host: str, *faults: str) -> Path:
        folder = self.folder("host")
        path = folder / HOSTS.get(host, host)
        path.write_text(f"#!{sys.executable}\n" + (ROOT / "tests/fixtures/plugin-hosts/host.py").read_text())
        path.chmod(0o755)
        (folder / "faults").write_text(json.dumps(faults))
        return path

    def commands(self) -> list[dict]:
        return [json.loads(line) for line in (self.directory / "host/log").read_text().splitlines()]

    def market(self, harm: str = "") -> module.Market:
        """The repository with the two tags, in a new directory of its own."""
        self.number += 1
        self.directory = self.root / str(self.number)
        self.directory.mkdir()
        tools, home = self.folder("market-tools"), self.folder("market-home")
        (tools / "git").symlink_to(shutil.which("git"))
        market = module.Market(self.directory / "market.git", module.base_environment(home, home, tools))
        self.builds = {OLD: self.build(OLD), NEW: self.build(NEW, harm)}
        market.publish(self.builds[OLD], OLD, move_branch=True)
        market.publish(self.builds[NEW], NEW, move_branch=False)
        return market


class PublicTagsTests(HostCase):
    def check(self, host: str, *faults: str, harm: str = "", **changes: object) -> tuple[int, dict, str]:
        self.market(harm)
        values = {"host": host, "host-executable": self.program(host, *faults), "version": NEW, "repository": self.directory / "market.git",
                  "work": self.directory / "work", "output": self.directory / "record.json", **changes}
        errors = io.StringIO()
        with contextlib.redirect_stderr(errors), contextlib.redirect_stdout(io.StringIO()):
            code = public.main([word for name, value in values.items() if value is not None for word in (f"--{name}", str(value))])
        record = self.directory / "record.json"
        return code, json.loads(record.read_text()) if record.exists() else {}, errors.getvalue()

    def test_every_host_installs_updates_goes_back_and_uninstalls_with_the_data_intact(self):
        for host in HOSTS:
            with self.subTest(host):
                code, record, errors = self.check(host)
                self.assertEqual((code, record["status"], [check["id"] for check in record["checks"]]), (0, "passed", list(public.CHECKS)), errors)
                results = {check["id"]: check["detail"] for check in record["checks"]}
                self.assertEqual((results["update-keeps-data"]["version"], results["rollback-keeps-data"]["version"]), (NEW, OLD))
                self.assertEqual((results["update-keeps-data"]["workspacesUsed"], results["rollback-keeps-data"]["workspacesUsed"]), (2, 3))
                self.assertEqual(results["update-keeps-data"]["doctor"], {"package": "verified", "status": "configured", "verdict": "ok"})
                self.assertEqual({version: value["tag"] for version, value in results["tags"].items()},
                                 {version: module.tag_of(version) for version in (OLD, NEW)})
                self.assertIs(record["parameters"]["publicTags"], False)
                self.assertTrue(any("rehearsal" in limit for limit in record["limits"]))
                self.assertNotIn(str(self.root), json.dumps(record))
                self.assertFalse((self.directory / "work").exists())
                calls = self.commands()
                self.assertTrue(all(call["home"].startswith(f"{self.directory}/work/") for call in calls))
                self.assertFalse({name for call in calls for name in call["names"]} & {"OPENAI_API_KEY", "CODEX_HOME", "OPENCODE_CONFIG", "XDG_DATA_HOME"})

    def test_what_a_host_does_wrong_fails_its_check(self):
        for host, fault, failed in (("claude-code", "loses-data", "update-keeps-data"), ("codex", "loses-data", "uninstall-keeps-data"),
                                    ("opencode", "loses-data", "update-keeps-data"), ("codex", "keeps-the-old-version", "update-keeps-data"),
                                    ("claude-code", "no-connection", "host-connection"), ("codex", "no-connection", "host-connection"),
                                    ("opencode", "no-connection", "host-connection")):
            other = "update_and_rollback" if failed == "host-connection" else "fresh"  # the half that this case does not need
            with self.subTest(host=host, fault=fault), mock.patch.object(module, "SERVICE_SECONDS", 1), \
                    mock.patch.object(public.PublicTags, other):
                code, record, errors = self.check(host, fault)
                self.assertEqual((code, failed in record["failed"]), (1, True), errors)

    def test_a_host_that_installs_other_files_than_those_of_the_tag_fails(self):
        """The installer finds them on Codex and OpenCode; on Claude Code, where it compares the version only, the script does."""
        for host, reason in (("claude-code", "the files of the installed package are not the ones of the given build"),
                             ("codex", "it is not the package that was verified: a file is not the one of its inventory"),
                             ("opencode", "Delete the copy before the rerun")):
            with self.subTest(host):
                code, record, errors = self.check(host, "changed-file")
                self.assertEqual((code, record["failed"]), (1, ["fresh-install", "update-keeps-data"]), errors)
                for check in record["checks"]:
                    if check["id"] in record["failed"]:
                        self.assertIn(reason, check["reason"])

    def test_the_script_itself_compares_the_installed_files_with_those_of_the_tag(self):
        """The change comes after the installer has ended, so only the comparison of the script can find it."""
        for host in HOSTS:
            install = module.HOSTS[host].install

            def changed(driver, version, install=install):
                install(driver, version)
                for skill in driver.profile.home.glob(".*/**/setup/SKILL.md"):
                    skill.write_text("changed after the installation")

            with self.subTest(host), mock.patch.object(module.HOSTS[host], "install", changed):
                code, record, errors = self.check(host)
                self.assertEqual((code, record["failed"]), (1, ["fresh-install", "update-keeps-data"]), errors)
                for check in record["checks"]:
                    if check["id"] in record["failed"]:
                        self.assertEqual(check["reason"], "the files of the installed package are not the ones of the given build")

    def test_a_new_version_that_harms_the_data_fails(self):
        with mock.patch.object(public.PublicTags, "fresh"):
            code, record, errors = self.check("codex", harm="for path in reports[:1]: path.unlink()")
        self.assertEqual((code, record["failed"]), (1, ["update-keeps-data"]), errors)
        self.assertIn("rollback-keeps-data", record["notRun"])

    def test_a_tag_that_is_not_there_leaves_the_rest_not_run(self):
        code, record, errors = self.check("codex", version="0.1.0-alpha.99")
        self.assertEqual((code, record["failed"]), (1, ["tags"]), errors)
        self.assertEqual(record["notRun"], [name for name in public.CHECKS if name != "tags"])

    def test_it_refuses_before_anything_is_written(self):
        self.assertIn("needs a host", self.check("none")[2])
        for changes, reason in (({"version": OLD}, "are the same"),
                                ({"host-executable": self.directory / "missing"}, "--host-executable does not exist"),
                                ({"repository": self.directory / "missing"}, "--repository does not exist"),
                                ({"work": self.directory}, "already exists")):
            with self.subTest(reason):
                code, record, errors = self.check("codex", **changes)
                self.assertEqual((code, record), (64, {}))
                self.assertIn(reason, errors)

    def test_without_a_repository_the_tags_come_from_the_public_address(self):
        """Nothing is downloaded: the script stops at its first step."""
        shields, protocols = [], []

        def place(_executable, _tools, _name, shield):
            shields.append(shield)

        def tags(run):
            profile, driver = run.profile("x")
            protocols.append((profile.env["GIT_ALLOW_PROTOCOL"], driver.market, (profile.home / ".gitconfig").read_text()))
            raise module.CheckFailed("stop")

        with mock.patch.object(module, "place_host", place), mock.patch.object(public.PublicTags, "tags", tags):
            _code, record, _errors = self.check("opencode", repository=None)
        self.assertEqual((record["parameters"]["publicTags"], record["parameters"]["from"]), (True, module.MARKETPLACE))
        self.assertFalse(any("rehearsal" in limit for limit in record["limits"]))
        self.assertNotIn("network-outbound", shields[0])
        self.assertIn("/Library/Keychains/", shields[0])
        self.assertEqual(protocols[0][:2], ("file:https", None))
        self.assertNotIn("insteadOf", protocols[0][2])


class HostTests(HostCase):
    """What the qualification adds to the check of the tags: a deleted directory, and an installation that follows the branch."""

    def qualification(self, host: str, *faults: str) -> module.Qualification:
        market = self.market()
        args = module.parse_args(self.arguments(**{"host": host, "host-executable": self.program(host, *faults), "build": self.builds[NEW],
                                                   "baseline": self.builds[OLD]}))
        args.work.mkdir()
        owner = module.Qualification(args)
        for folder in (owner.tools, owner.source):
            folder.mkdir()
        shutil.copy(ROOT / "install.sh", owner.source)
        (owner.tools / "git").symlink_to(shutil.which("git"))
        module.place_host(args.host_executable, owner.tools, module.HOSTS[host].program)
        owner.market = market
        return owner

    def test_every_host_follows_the_branch_and_reinstalls_a_deleted_package(self):
        for host in HOSTS:
            with self.subTest(host):
                owner = self.qualification(host)
                self.assertEqual(owner.follow_branch()["version"], NEW)
                profile, driver = owner.profile("deleted")
                shutil.rmtree(driver.place(NEW))
                self.assertTrue((driver.restore(NEW) / "launch").is_file())
                driver.uninstall()
                self.assertEqual(driver.rows(), [])

    def test_the_start_of_the_server_during_the_update_may_only_add_to_the_counters(self):
        """Only OpenCode starts it there. Another change of the data still fails on every host."""
        def count(profile, step):
            with contextlib.closing(sqlite3.connect(profile.home / ".local/share/agent-braid/telemetry/metrics.sqlite3")) as db, db:
                db.execute("UPDATE cells SET count = count + ?", (step,))

        def lose(profile):
            next(profile.data.glob("results/*/*/report.json")).unlink()

        for host, harm, reason in (("claude-code", lambda profile: count(profile, 1), "data paths differ"),
                                   ("codex", lambda profile: count(profile, 1), "data paths differ"),
                                   ("opencode", lambda profile: count(profile, -1000), "went down"), ("opencode", lose, "is gone"),
                                   ("opencode", lambda profile: (profile.data / "new").write_text(""), "new paths that are not results")):
            with self.subTest(host=host, reason=reason):
                owner = self.qualification(host)
                follow = module.HOSTS[host].follow

                def followed(driver, owner=owner, follow=follow, harm=harm):
                    follow(driver)
                    harm(driver.profile)
                    # The comparison right after the change must find it: the later use could hide a small loss.
                    owner.use = mock.Mock(side_effect=AssertionError("the version was used after the harm"))
                with mock.patch.object(module.HOSTS[host], "follow", followed), self.assertRaisesRegex(module.CheckFailed, reason):
                    owner.follow_branch()

    def test_a_package_outside_the_isolated_home_is_refused(self):
        owner = self.qualification("claude-code")
        _profile, driver = owner.profile("x")
        with self.assertRaisesRegex(module.CheckFailed, "outside the isolated home"):
            driver.checked(module.plugin_of(self.builds[NEW]), NEW)

    def test_codex_still_starts_a_plugin_whose_marketplace_is_gone(self):
        _profile, driver = self.qualification("codex").profile("x")
        driver.place(NEW)
        driver.host("plugin", "marketplace", "remove", "agent-braid")
        self.assertTrue(driver.rows())
        with self.assertRaisesRegex(module.CheckFailed, "the host has"):
            driver.installed(NEW)

    def test_a_deleted_package_of_opencode_is_put_back_by_the_script_and_the_check_is_not_run(self):
        owner = self.qualification("opencode")
        _profile, driver = owner.profile("commands")
        shutil.rmtree(driver.place(NEW))
        source, = driver.rows()
        driver.uninstall()
        with self.assertRaisesRegex(module.CheckFailed, "no server"):  # with the commands of the host alone
            driver.host("plugin", "add", source)
        profile, driver = owner.profile("deleted")
        place = {"package": driver.place(NEW)}
        shutil.rmtree(place["package"])
        with mock.patch.object(owner.record, "run"):  # the two checks of the running server
            owner.deleted_directory(profile, driver, place, profile.repository("app"), ())
        result = owner.record.results["reinstall-after-deletion"]
        self.assertEqual((result["result"], result["reason"]), (module.NOT_RUN, driver.no_reinstallation))
        self.assertTrue((place["package"] / "launch").is_file())

    def test_opencode_with_two_sources_or_the_server_of_an_old_directory_fails(self):
        owner = self.qualification("opencode", "old-server")
        with self.assertRaisesRegex(module.CheckFailed, "server of another package"):
            owner.follow_branch()
        _profile, driver = owner.profile("two")
        driver.install(OLD)
        source, = driver.rows()
        with self.assertRaisesRegex(module.CheckFailed, "two would hide each other"):  # the installer refuses the second one
            driver.install(NEW)
        driver.host("plugin", "add", source.replace(OLD, NEW))  # the command of the host does not
        with self.assertRaisesRegex(module.CheckFailed, "the host has"):
            driver.installed(NEW)


class RunbookTests(unittest.TestCase):
    def test_the_runbook_has_one_command_that_the_script_accepts_for_each_host(self):
        text = (ROOT / "docs/tooling/RELEASE_RUNBOOK.md").read_text(encoding="utf-8")
        lines = [line for line in text.replace("\\\n", " ").splitlines() if line.startswith("python3 scripts/check_public_tags.py ")]
        found = [public.parse_args(line.replace("<version>", NEW).split()[2:]) for line in lines]
        self.assertEqual([args.host for args in found], list(HOSTS))
        self.assertEqual({(args.baseline_version, args.repository) for args in found}, {(OLD, None)})


if __name__ == "__main__":
    unittest.main()
