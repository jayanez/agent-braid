# SPDX-License-Identifier: AGPL-3.0-only
"""What a Git too old for the variables of an analysis is refused, and what is asked of it.

``scripts/try_old_git.py`` tries a real Git; ``.github/workflows/old-git.yml`` runs it with old ones. Here the installed Git
stands in for them: a script in front of it gives the older version and takes away the variable that the older one does not
read. So these tests show the rules of this code, and not what an old Git does.
"""

import io
import json
import os
from pathlib import Path
import subprocess
import tempfile
import threading
import unittest
from unittest.mock import patch

from agent_braid import cli, git_adapter, git_integration_prototype, git_replay, plugin_registry
from agent_braid.git_analysis_env import (CONFIG_OVERRIDES, FIXED, GIT_CONFIGURATION, GIT_FETCHES, GIT_TOO_OLD, GIT_UNREADABLE,
                                          analysis_environment, asked_once, closed_environment, git_refusal, git_version,
                                          parse_git_version)
from agent_braid.git_process import GitCommandBudget
from agent_braid.tooling_mcp import ToolingConfig, ToolingService
from scripts import try_old_git

REAL = subprocess.run(["/bin/sh", "-c", "command -v git"], capture_output=True, check=True).stdout.decode().strip()
OLD = "unset GIT_CONFIG_COUNT"  # before 2.31
# Every command but the fetch takes the repository for one of another user. An upload-pack before 2.45.1 does not look at the
# owner; that of the installed Git does.
FOREIGN = "case \"$*\" in *' fetch '*) ;; *) GIT_TEST_ASSUME_DIFFERENT_OWNER=1; export GIT_TEST_ASSUME_DIFFERENT_OWNER;; esac"
LAZY = "GIT_NO_LAZY_FETCH=0; export GIT_NO_LAZY_FETCH"  # before 2.45.1; without the 0, a newer upload-pack sets a 1 itself


class Case(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.log = self.root / "git.log"

    def stand_in(self, version, change=":"):
        """For the rest of the test, ``git`` says ``version`` and logs its arguments."""
        place = self.root / "bin"
        if not place.exists():
            place.mkdir()
            started = patch.dict(os.environ, {"PATH": f"{place}{os.pathsep}{os.environ['PATH']}"})
            started.start()
            self.addCleanup(started.stop)
        (place / "git").write_text(f"#!/bin/sh\nprintf '%s\\n' \"$*\" >> '{self.log}'\n"
                                   f"case \"$*\" in *version) {version}; exit;; esac\n{change}\nexec '{REAL}' \"$@\"\n")
        (place / "git").chmod(0o755)

    def old(self, version, change=":"):
        self.stand_in(f"echo 'git version {version}'", change)

    def commands(self):
        lines = self.log.read_text().splitlines() if self.log.exists() else []
        self.log.unlink(missing_ok=True)
        return lines

    def fixture(self):
        place = self.root / "fixture"
        place.mkdir()
        made = try_old_git.Fixture(place)
        self.commands()
        return made


class EveryWayTests(Case):
    """The whole trial: controls, ways and expected answers are those of the script."""

    def trial(self, version, change, **options):
        self.old(version, change)
        place = self.root / "trial"
        place.mkdir()
        record = try_old_git.trial(place, integration=False, **options)
        self.assertEqual(record["wrong"], [], json.dumps(record, indent=1))
        return record

    def test_before_2_31_every_way_is_refused_and_nothing_starts(self):
        record = self.trial("2.30.9 (Apple Git-130)", OLD)
        self.assertEqual({row["answer"] for row in record["tries"]},
                         {GIT_TOO_OLD, "{} {} guard-error:git-unavailable guard-error:git-unavailable"})

    def test_2_43_answers_and_refuses_to_fetch_from_a_partial_clone(self):
        owner = "case \"$2 $*\" in *' fetch '*) ;; *'/foreign '*) GIT_TEST_ASSUME_DIFFERENT_OWNER=1; " \
            "export GIT_TEST_ASSUME_DIFFERENT_OWNER;; esac"
        with patch.object(os, "chown"):  # only root can give a file away
            record = self.trial("2.43.0", f"{LAZY}\n{owner}", foreign=True)
        for name in ("partial", "beside", "foreign"):
            self.assertEqual(record["controls"][f"fetch from {name}"], ["transport"])  # what the refusal is for
        answers = {row["way"]: row["answer"] for row in record["tries"] if row["repository"] == "foreign"}
        self.assertEqual(set(answers), {"analysis", "replay", "prepare"})
        self.assertNotIn("independent-candidate", answers["analysis"])
        self.assertEqual({(row["repository"], row["way"]) for row in record["tries"] if row["answer"] == GIT_FETCHES},
                         {("partial", "replay"), ("partial", "prepare")})

    def test_a_hook_check_that_uses_an_old_git_is_a_wrong_row(self):
        with patch.object(try_old_git.Fixture, "command", return_value={}):  # `{}`, and nothing recorded
            self.old("2.30.9", OLD)
            place = self.root / "trial"
            place.mkdir()
            wrong = try_old_git.trial(place, integration=False)["wrong"]
        self.assertEqual([row.partition(":")[0] for row in wrong], ["hook in planted"])


class RefusalTests(Case):
    def refusal(self, **options):
        return git_refusal(analysis_environment(), **options)

    def test_the_versions(self):
        for text, version in (("2.31.0", (2, 31, 0)), ("2.39.5 (Apple Git-154)", (2, 39, 5)), ("2.46.GIT", (2, 46, 0)),
                              ("2.45.0.rc1", (2, 45, 0)), ("3.0.1", (3, 0, 1))):
            self.assertEqual(parse_git_version(f"git version {text}\n".encode()), version)
        for text in (b"", b"git version \n", b"something else\n", b"git version unknown\n"):
            self.assertIsNone(parse_git_version(text))
        for version, refusal in (("1.9.5", GIT_TOO_OLD), ("2.9.0", GIT_TOO_OLD), ("2.30.9", GIT_TOO_OLD), ("2.31.0", None),
                                 ("2.31.0.rc0", None), ("2.54.0", None), ("3.0.0", None), ("next", GIT_UNREADABLE)):
            with self.subTest(version):
                self.old(version)
                self.assertEqual(self.refusal(), refusal)
        self.stand_in("exit 1")
        self.assertEqual(self.refusal(), GIT_UNREADABLE)

    def test_what_makes_a_repository_one_that_can_fetch(self):
        repository = self.root / "repository"
        subprocess.run([REAL, "init", "-q", str(repository)], check=True)
        config = repository / ".git" / "config"
        plain = config.read_text() + '[remote "origin"]\n\turl = https://example.invalid/x\n'
        (self.root / "more").write_text('[remote "x"]\n\tpromisor = true\n')
        # The three settings of promisor-remote.c, in the forms in which a file can hold them; the value does not matter.
        for text in ('[remote "origin"]\n\tpromisor = true\n', '[REMOTE "a.b\\"c"]\n\tPromisor\n', "[remote.x]\n\tpromisor = 1\n",
                     '[remote]\n\tpromisor = true\n', '[remote "x"]\n\tpromisor = false\n',
                     '[remote "x"]\n\tpartialCloneFilter = blob:none\n', "[extensions]\n\tpartialClone = origin\n",
                     f"[include]\n\tpath = {self.root / 'more'}\n"):
            config.write_text(plain + text)
            for version, refusal in (("2.31.0", GIT_FETCHES), ("2.45.0", GIT_FETCHES), ("2.45.1", None)):
                with self.subTest(text=text, version=version):
                    self.old(version)
                    self.assertEqual(self.refusal(fetch_from=repository), refusal)
            self.assertIsNone(self.refusal())
        self.old("2.43.0")
        config.write_text(plain)
        self.assertIsNone(self.refusal(fetch_from=repository))
        config.write_text(plain + "[broken\n")
        self.assertEqual(self.refusal(fetch_from=repository), GIT_CONFIGURATION)

    def test_the_settings_of_a_repository_of_another_user_are_read(self):
        fixture = self.fixture()
        self.old("2.43.0", FOREIGN)
        shown = subprocess.run(["git", "-C", str(fixture.partial), "config", "--get-regexp", "promisor"],
                               env=analysis_environment(), capture_output=True, check=False)
        self.assertEqual((shown.returncode, shown.stdout), (1, b""))  # the trap: Git leaves them out and reports no error
        self.assertEqual(self.refusal(fetch_from=fixture.partial), GIT_FETCHES)
        self.assertIsNone(self.refusal(fetch_from=fixture.planted))

    def test_settings_that_git_did_not_read_are_not_taken_for_none(self):
        fixture = self.fixture()
        for answer in ("exit 1", "exit 0", "printf 'remote.x.url\\0'"):
            self.old("2.43.0", f"case \"$*\" in *' config '*) {answer}; exit;; esac")
            for repository in (fixture.partial, fixture.planted):
                with self.subTest(answer, repository=repository.name):
                    self.assertEqual(self.refusal(fetch_from=repository), GIT_CONFIGURATION)

    def test_the_question_is_about_the_repository_that_the_fetch_opens(self):
        """``git config`` looks in the directories above; ``git upload-pack`` does not, and tries ``<name>.git`` instead."""
        fixture = self.fixture()
        self.old("2.43.0")
        holder = fixture.beside.parent
        self.assertIsNone(self.refusal(fetch_from=holder))
        self.assertEqual(self.refusal(fetch_from=fixture.beside), GIT_CONFIGURATION)
        fixture.git(holder, "config", "core.worktree", fixture.beside)  # now Git says that this is the top directory
        self.assertEqual(fixture.git(fixture.beside, "rev-parse", "--show-toplevel"), str(fixture.beside))
        self.assertEqual(self.refusal(fetch_from=fixture.beside), GIT_CONFIGURATION)
        (fixture.beside / ".git").mkdir()  # no repository, so the fetch goes on to the next name
        self.assertEqual(self.refusal(fetch_from=fixture.beside), GIT_CONFIGURATION)
        self.assertEqual(self.refusal(fetch_from=fixture.root / "missing"), GIT_CONFIGURATION)
        self.assertEqual(self.refusal(fetch_from=Path(os.path.relpath(holder))), GIT_CONFIGURATION)  # the fetch runs elsewhere

    def test_every_ordinary_form_of_a_repository_is_read(self):
        fixture = self.fixture()
        outer, bare, linked, link = (self.root / name for name in ("outer", "bare.git", "a: linked", "link"))
        for args in (("clone", "-q", fixture.beside.parent, outer), ("clone", "-q", "--bare", outer, bare),
                     ("-C", outer, "worktree", "add", "-q", "--detach", linked),
                     ("-C", outer, "-c", "protocol.file.allow=always", "submodule", "--quiet", "add", bare, "module")):
            subprocess.run([REAL, *map(str, args)], check=True, capture_output=True, env=fixture.environment())
        link.symlink_to(self.root)
        self.assertTrue((linked / ".git").is_file() and (outer / "module/.git").is_file())
        self.old("2.43.0")
        for repository in (outer, outer / ".git", bare, linked, outer / "module", link / "outer", link / linked.name):
            shared = Path(fixture.git(repository, "rev-parse", "--path-format=absolute", "--git-common-dir"))
            with self.subTest(repository.name):
                self.assertIsNone(self.refusal(fetch_from=repository))
                before = (shared / "config").read_bytes()
                fixture.git(repository, "config", "remote.x.promisor", "true")
                self.assertEqual(self.refusal(fetch_from=repository), GIT_FETCHES)
                (shared / "config").write_bytes(before)

    def test_the_environment_of_a_caller_is_closed(self):
        given = {"PATH": os.environ["PATH"], "GIT_CONFIG_COUNT": "2", "GIT_CONFIG_KEY_0": "safe.directory",
                 "GIT_CONFIG_VALUE_0": "/x", "GIT_CONFIG_KEY_1": "core.fsmonitor", "GIT_CONFIG_VALUE_1": "/x/monitor",
                 "GIT_CONFIG_PARAMETERS": "'core.fsmonitor'='/x/monitor'", "GIT_ALLOW_PROTOCOL": "file"}
        env = closed_environment(given)
        self.assertEqual(given["GIT_CONFIG_COUNT"], "2")
        shown = {key: subprocess.run([REAL, "-C", str(self.root), "config", "--get", key], env=env, capture_output=True,
                                     check=True).stdout.decode().strip() for key in ("safe.directory", "core.fsmonitor")}
        self.assertEqual(shown, {"safe.directory": "/x", "core.fsmonitor": "false"})
        self.assertEqual(env["GIT_NO_LAZY_FETCH"], "1")
        self.assertNotIn("file", env["GIT_ALLOW_PROTOCOL"])
        self.assertEqual(int(env["GIT_CONFIG_COUNT"]), 2 + len(CONFIG_OVERRIDES))


class FirstCommandTests(Case):
    """The question comes before every command that names the repository, and once."""

    def test_an_old_git_gets_no_command_in_the_repository(self):
        fixture = self.fixture()
        self.old("2.30.9", OLD)
        home = fixture.root / "state"
        for way in (lambda: fixture.analysis(fixture.planted), lambda: fixture.worktree(fixture.planted),
                    lambda: fixture.replay(fixture.planted), lambda: fixture.prepare(fixture.planted),
                    lambda: plugin_registry.plan_setup(home, [fixture.planted]),
                    lambda: plugin_registry.plan_registration(home, fixture.planted),
                    lambda: plugin_registry.discover(home, [fixture.root])):
            with self.assertRaises(ValueError) as caught:
                way()
            self.assertEqual(str(caught.exception), GIT_TOO_OLD)
            for line in self.commands():
                self.assertNotIn(str(fixture.planted), line)
        self.assertEqual(fixture.started(), [])

    def test_a_registration_is_applied_only_with_a_git_that_is_accepted(self):
        fixture = self.fixture()
        home = fixture.root / "state"
        preview = plugin_registry.plan_setup(home, [fixture.planted])
        self.old("2.30.9", OLD)
        with self.assertRaisesRegex(plugin_registry.RegistryError, "older than 2.31"):
            plugin_registry.apply(home, preview, preview["previewDigest"])
        self.assertEqual(self.commands(), ["--version"])
        self.assertFalse(home.exists())

    def test_evidence_that_an_old_git_cannot_check_is_not_rejected(self):
        fixture = self.fixture()
        bundle, _ = git_replay.produce(fixture.request(fixture.planted))
        self.old("2.30.9", OLD)
        self.assertEqual(git_replay.verify(bundle, str(fixture.planted)), {"status": "unverified", "reason": GIT_TOO_OLD})

    def test_a_git_without_a_version_registers_nothing(self):
        fixture = self.fixture()
        home = fixture.root / "state"
        for version, reason in (("exit 1", "does not run"), ("exit 128", "does not run"), ("echo something", GIT_UNREADABLE)):
            self.stand_in(version)
            for way in (lambda: plugin_registry.plan_setup(home, [fixture.planted]),
                        lambda: plugin_registry.plan_registration(home, fixture.planted),
                        lambda: plugin_registry.discover(home, [fixture.root])):
                with self.subTest(version), self.assertRaisesRegex(plugin_registry.RegistryError, reason):
                    way()
                self.assertEqual(self.commands(), ["--version"])

    def service(self, fixture, repository):
        results = self.root / "results"
        results.mkdir(exist_ok=True)
        grants = self.root / "grants"
        return ToolingService(ToolingConfig(repository, results, runtime_enabled=True, grant_store=grants)), results

    def private(self, fixture, repository):
        operations = fixture.request(repository)["operations"]
        return {"gitRuntimeRequestVersion": "0.1.0-alpha", "repository": str(repository), "baseRevision": fixture.base,
                "operations": [{**operation, "declaredWrites": [path]} for operation, path in zip(operations, ("a.txt", "b.txt"))],
                "order": ["left", "right"], "expectedFinalTree": fixture.both}

    def calls(self, fixture, repository):
        service, results = self.service(fixture, repository)
        request, private = fixture.request(repository), self.private(fixture, repository)
        for name, arguments in (("analyze-work", {"kind": "git", "request": request}), ("analyze", {"request": private}),
                                ("prepare", {"request": private, "runDirectory": str(results / "run"), "mode": "parallel"})):
            yield name, service.invoke(name, arguments, threading.Event())

    def test_one_question_for_each_analysis(self):
        fixture = self.fixture()
        self.old("2.54.0")
        for way in (fixture.analysis, fixture.replay, fixture.prepare):
            way(fixture.planted)
            self.assertEqual(sum(line.endswith(" version") for line in self.commands()), 1)

    def test_one_question_for_each_call_of_a_tool(self):
        fixture = self.fixture()
        self.old("2.54.0")
        for name, envelope in self.calls(fixture, fixture.planted):
            with self.subTest(name):
                self.assertEqual(envelope["status"], "ok", envelope["summary"])
                lines = self.commands()
                self.assertEqual(sum(line.endswith(" version") for line in lines), 1)
                self.assertTrue(lines[0].endswith(" version"), lines[0])

    def test_one_question_for_each_call_of_the_standalone_server(self):
        fixture = self.fixture()
        service, _ = self.service(fixture, fixture.planted)
        self.old("2.54.0")
        service.runtime.invoke("prepare", {"request": self.private(fixture, fixture.planted),
                                           "runDirectory": str(self.root / "results/run")}, threading.Event())
        self.assertEqual(sum(line.endswith(" version") for line in self.commands()), 1)

    def test_the_tools_say_the_reason(self):
        fixture = self.fixture()
        self.old("2.30.9", OLD)
        for name, envelope in self.calls(fixture, fixture.planted):
            with self.subTest(name):
                self.assertEqual((envelope["status"], GIT_TOO_OLD in envelope["summary"]), ("refused", True), envelope["summary"])
                self.assertFalse([line for line in self.commands() if str(fixture.planted) in line])
        self.old("2.43.0", LAZY)
        for name, envelope in self.calls(fixture, fixture.partial):
            with self.subTest(name):
                if name == "analyze-work":
                    self.assertEqual(envelope["status"], "ok", envelope["summary"])
                else:
                    self.assertEqual((envelope["status"], GIT_FETCHES in envelope["summary"]), ("refused", True),
                                     envelope["summary"])
        self.assertEqual(fixture.started(), [])

    def test_the_question_counts_in_the_budget_and_is_not_kept(self):
        env, budget = analysis_environment(), GitCommandBudget(temp_root=Path(os.devnull))
        with asked_once():
            self.assertEqual(git_version(env, budget), git_version(env, budget))
            with asked_once():
                git_version(env, budget)
            self.assertEqual(budget.commands, 1)
        git_version(env, budget)
        self.assertEqual(budget.commands, 2)
        with asked_once():
            git_version(env, budget)
            self.old("2.30.9")
            self.assertEqual(git_version(analysis_environment(), budget), (2, 30, 9))  # another search path


class IntegrationPrototypeTests(Case):
    """The parallel integration. Its module cannot change, so what it calls closes its environment."""

    def request(self, fixture, repository, left):
        return {"gitIntegrationPrototypeRequestVersion": "0.1.0-alpha", "repository": str(repository),
                "baseRevision": fixture.base, "targetRef": "refs/heads/target", "operations": [
                    {"instanceId": name, "attemptId": name + "-1", "source": {"kind": "commit", "revision": fixture.tips[name]},
                     "dependencies": [], "reads": [], "writes": [path], "sharedResources": [], "footprintComplete": True}
                    for name, path in ((left, "sub" if left == "moved" else "a.txt"), ("right", "b.txt"))]}

    def run_prototype(self, request):
        original = git_integration_prototype.GitCommandBudget

        def budget(**values):  # macOS cannot limit the memory of a child
            return original(**{**values, "max_process_address_space_bytes": None})
        with patch.object(git_integration_prototype, "GitCommandBudget", budget):
            return git_integration_prototype.run_prototype(request)

    def test_the_monitor_of_the_repository_does_not_start(self):
        fixture = self.fixture()
        fixture.git(fixture.planted, "update-ref", "refs/heads/target", fixture.base)
        fixture.started()
        for left, status in (("moved", "manual-review"), ("left", "completed")):
            self.assertEqual(self.run_prototype(self.request(fixture, fixture.planted, left))["status"], status)
            self.assertEqual(fixture.started(), [])

    def test_every_diff_in_the_repository_has_the_closed_environment(self):
        fixture = self.fixture()
        fixture.git(fixture.planted, "update-ref", "refs/heads/target", fixture.base)
        seen = {}

        def record(module):
            run_git = module.run_git

            def run(repository, args, *, env, **options):
                if "diff" in args and Path(repository) == fixture.planted:
                    seen.setdefault(module.__name__.rpartition(".")[2], []).append(env)
                return run_git(repository, args, env=env, **options)
            return patch.object(module, "run_git", run)
        with record(git_adapter), record(git_replay):
            self.assertEqual(self.run_prototype(self.request(fixture, fixture.planted, "left"))["status"], "completed")
        self.assertEqual(set(seen), {"git_adapter", "git_replay"})
        for env in sum(seen.values(), []):
            self.assertLessEqual(FIXED.items(), env.items())
            count = int(env["GIT_CONFIG_COUNT"])
            given = [(env[f"GIT_CONFIG_KEY_{index}"], env[f"GIT_CONFIG_VALUE_{index}"]) for index in range(count)]
            self.assertEqual(given, [("safe.directory", str(fixture.planted)), *CONFIG_OVERRIDES])

    def test_no_missing_object_is_asked_for(self):
        fixture = self.fixture()
        fixture.git(fixture.partial, "update-ref", "refs/heads/target", fixture.base)
        (fixture.partial / ".git/objects" / fixture.base[:2] / fixture.base[2:]).unlink()
        fixture.started()
        self.assertEqual(self.run_prototype(self.request(fixture, fixture.partial, "left"))["status"], "stale-base")
        self.assertEqual(fixture.started(), [])

    def test_the_command_refuses_an_old_git_before_it_reads_the_repository(self):
        fixture = self.fixture()
        for version, change, repository, reason in (("2.30.9", OLD, fixture.planted, GIT_TOO_OLD),
                                                    ("2.43.0", LAZY, fixture.beside, GIT_CONFIGURATION),
                                                    ("2.43.0", LAZY, fixture.partial, GIT_FETCHES),
                                                    ("2.43.0", f"{LAZY}\n{FOREIGN}", fixture.partial, GIT_FETCHES)):
            self.old("2.54.0")
            fixture.git(repository, "update-ref", "refs/heads/target", fixture.base)
            fixture.started()
            path = self.root / "request.json"
            path.write_text(json.dumps(self.request(fixture, repository, "left")))
            self.old(version, change)
            with self.subTest(version, change=change), patch("sys.stdout", io.StringIO()) as output:
                self.commands()
                self.assertEqual(cli.main(["prototype-git", str(path), "--report-output", str(self.root / "report.json")]), 2)
                self.assertEqual(json.loads(output.getvalue()), {"status": "rejected", "reason": reason})
                asked = [line for line in self.commands() if str(repository) in line]
                self.assertTrue(all(" config " in line for line in asked), asked)
                self.assertEqual(fixture.started(), [])


if __name__ == "__main__":
    unittest.main()
