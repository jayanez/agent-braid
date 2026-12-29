# SPDX-License-Identifier: AGPL-3.0-only
"""The watch of ``plugin-dist`` and the steps of the runbook around it: each one stops at a wrong branch, release or setting.

GitHub is a local bare repository with real Git, and ``gh`` is a stand-in that reads it. So these tests say nothing about GitHub, its
signatures or its settings.
"""
from datetime import date
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from scripts import check_plugin_channel as channel
from tests.test_release_attestation import CONDITIONS, REPO, SOURCE, VERSION, shell_block

ROOT = Path(__file__).resolve().parents[1]
RUNBOOK = (ROOT / "docs/tooling/RELEASE_RUNBOOK.md").read_text(encoding="utf-8")
WORKFLOW = (ROOT / ".github/workflows/plugin-channel.yml").read_text(encoding="utf-8")
TAG = f"agent-braid--v{VERSION}"
URL = f"https://github.com/{REPO}.git"
INVENTORY, ARCHIVE = f"agent-braid-{VERSION}-files.sha256", f"agent-braid-{VERSION}-source.tar.gz"
RECORD = "docs/record.md"

GH = f'''#!{sys.executable}
import hashlib, json, os, pathlib, shutil, subprocess, sys
world = pathlib.Path(os.environ["WORLD"])
def git(*args):
    return subprocess.run(["git", "--git-dir", str(world / "remote.git"), *args], capture_output=True, text=True, check=True).stdout.strip()
args = sys.argv[1:]
if args[0] == "api" and len(args) == 2:
    path = args[1].removeprefix("repos/{REPO}/")
    try:
        if path.startswith("git/ref/"):
            print(json.dumps({{"object": {{"sha": git("rev-parse", "refs/" + path[8:])}}}}))
        elif path.startswith("git/commits/"):
            print(json.dumps({{"tree": {{"sha": git("rev-parse", path[12:] + "^{{tree}}")}}}}))
        else:
            print((world / "release.json").read_text())
    except (OSError, subprocess.CalledProcessError):
        sys.exit("gh: Not Found (HTTP 404)")
elif args[:2] == ["release", "download"]:
    if (world / "offline").exists():
        sys.exit("error connecting to api.github.com")
    for name in ("{INVENTORY}", "{ARCHIVE}"):
        shutil.copy(world / name, name)
elif args[:2] == ["attestation", "verify"] and " ".join(args[3:]) == {CONDITIONS!r}:
    sys.exit(hashlib.sha256(pathlib.Path(args[2]).read_bytes()).hexdigest() not in (world / "attested").read_text().split())
else:
    sys.exit(2)
'''


class World(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.base = Path(directory.name).resolve()
        (self.base / "bin").mkdir()
        self.env = {
            "PATH": f"{self.base / 'bin'}:{Path(sys.executable).parent}:{os.environ['PATH']}", "HOME": str(self.base), "TMPDIR": str(self.base), "WORLD": str(self.base),
            "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": f"url.file://{self.base}/remote.git.insteadOf", "GIT_CONFIG_VALUE_0": URL,
            **{f"GIT_{who}_{what}": "x@example.invalid" for who in ("AUTHOR", "COMMITTER") for what in ("NAME", "EMAIL")}}

    def stand_in(self, text):
        path = self.base / "bin/gh"
        path.write_text(text)
        path.chmod(0o755)

    def git(self, *args, cwd=None):
        return subprocess.run(["git", *args], cwd=cwd or self.base, env=self.env, capture_output=True, text=True, check=True).stdout.strip()

    def bash(self, script):
        result = subprocess.run(["bash", "-c", script], cwd=self.base, env=self.env, capture_output=True, text=True)
        return result.returncode, result.stdout + result.stderr


class ChannelTests(World):
    def setUp(self):
        super().setUp()
        self.stand_in(GH)
        self.git("init", "-q", "--bare", "remote.git")
        self.work = self.base / "package"
        self.git("init", "-q", "-b", "dist", str(self.work))
        self.old = self.commit({"old": "old\n"})
        self.push(f"{self.old}:refs/heads/plugin-dist")
        (self.work / "old").unlink()
        self.package = self.commit({"README.md": "x\n", "plugins/agent-braid/launch": "launch\n", "plugins/agent-braid/provenance.json":
                                    json.dumps({"version": VERSION, "sourceCommit": SOURCE}, indent=2) + "\n"})
        self.git("tag", "-a", TAG, "-m", "x", cwd=self.work)
        self.push(f"refs/tags/{TAG}")
        files = sorted(path for path in self.work.rglob("*") if path.is_file() and ".git" not in path.relative_to(self.work).parts)
        (self.base / INVENTORY).write_text("".join(f"{hashlib.sha256(path.read_bytes()).hexdigest()}  ./{path.relative_to(self.work)}\n" for path in files))
        (self.base / ARCHIVE).write_text("source\n")
        self.attest()
        self.release(draft=False, immutable=True)
        self.entry = {"version": VERSION, "sourceCommit": SOURCE, "packageCommit": self.package,
                      "inventorySha256": hashlib.sha256((self.base / INVENTORY).read_bytes()).hexdigest(), "record": RECORD}
        # A checkout of develop, with the script, the guide and the list of this repository.
        self.checkout = self.base / "develop"
        for name in ("scripts/check_plugin_channel.py", "docs/tooling/NATIVE_PLUGINS.md"):
            (self.checkout / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(ROOT / name, self.checkout / name)
        (self.checkout / RECORD).write_text("record\n")
        self.git("init", "-q", "-b", "develop", str(self.checkout))
        self.releases([self.entry])

    def commit(self, files):
        for name, text in files.items():
            (self.work / name).parent.mkdir(parents=True, exist_ok=True)
            (self.work / name).write_text(text)
        self.git("add", "-A", cwd=self.work)
        self.git("commit", "-qm", "x", cwd=self.work)
        return self.git("rev-parse", "HEAD", cwd=self.work)

    def push(self, *refs, cwd=None):
        self.git("push", "-q", "--force", URL, *refs, cwd=cwd or self.work)

    def attest(self):
        (self.base / "attested").write_text("".join(hashlib.sha256((self.base / name).read_bytes()).hexdigest() + "\n" for name in (INVENTORY, ARCHIVE)))

    def release(self, **state):
        (self.base / "release.json").write_text(json.dumps(state))

    def releases(self, attested, **until):
        (self.checkout / "docs/tooling/plugin-releases.json").write_text(json.dumps({"attested": attested, **until}))
        self.git("add", "-A", cwd=self.checkout)
        self.git("commit", "--allow-empty", "-qm", "x", cwd=self.checkout)
        self.push("HEAD:refs/heads/develop", cwd=self.checkout)

    def pending(self, commit=None, last_day="9999-12-31"):
        self.releases([], until_first_attested={"version": "0.1.0-alpha.9", "commit": commit or self.old, "last_day": last_day})

    def watch(self, *args, **env):
        result = subprocess.run([sys.executable, "-B", str(self.checkout / "scripts/check_plugin_channel.py"), *args], cwd=self.base,
                                env={**self.env, **env}, capture_output=True, text=True)
        return result.returncode, result.stdout + result.stderr

    def tip(self, ref="refs/heads/plugin-dist"):
        return self.git("--git-dir", "remote.git", "rev-parse", ref)

    def test_before_the_first_attested_release_an_unmoved_branch_passes_with_a_warning_and_only_until_the_day(self):
        self.pending()
        summary = self.base / "summary"
        status, output = self.watch(GITHUB_ACTIONS="true", GITHUB_STEP_SUMMARY=str(summary))
        self.assertEqual(status, 0, output)
        self.assertTrue(output.startswith("NOT ATTESTED: plugin-dist gives 0.1.0-alpha.9"), output)
        self.assertIn("::warning title=plugin-dist::NOT ATTESTED", output)
        self.assertIn("NOT ATTESTED", summary.read_text())
        self.pending(last_day="2026-12-28")
        status, output = self.watch(GITHUB_ACTIONS="true")
        self.assertEqual(status, 1)
        self.assertIn("::error title=plugin-dist::FAILED: plugin-dist still gives 0.1.0-alpha.9", output)

    def test_before_the_first_attested_release_a_moved_branch_fails(self):
        self.pending()
        self.push(f"{self.package}:refs/heads/plugin-dist")  # even to a good one: the list does not have it
        status, output = self.watch()
        self.assertEqual(status, 1)
        self.assertIn(f"plugin-dist moved to {self.package}", output)

    def test_with_a_release_in_the_list_only_its_files_pass(self):
        self.assertIn("not those of an attested release", self.watch()[1])  # still the old branch
        self.push(f"{self.package}:refs/heads/plugin-dist")
        status, output = self.watch(GITHUB_ACTIONS="true")
        self.assertEqual(status, 0, output)
        self.assertIn(f"::notice title=plugin-dist::plugin-dist ({self.package}) has the files of {VERSION}", output)
        # A return to the same files with a new commit is the same release. Another file, or only another mode, is not.
        again = self.git("commit-tree", f"{self.package}^{{tree}}", "-p", self.package, "-m", "return", cwd=self.work)
        self.push(f"{again}:refs/heads/plugin-dist")
        self.assertEqual(self.watch()[0], 0)
        (self.work / "plugins/agent-braid/launch").chmod(0o755)
        for files in ({}, {"added": "x\n"}):
            self.push(f"{self.commit(files)}:refs/heads/plugin-dist")
            self.assertEqual(self.watch()[0], 1)

    def test_a_release_that_does_not_hold_fails_also_when_the_branch_has_its_files(self):
        self.push(f"{self.package}:refs/heads/plugin-dist")
        self.assertEqual(self.watch()[0], 0)
        other = "d" * 40
        lists = {"withdrawn": ({"withdrawn": True}, "not withdrawn"), "source commit": ({"sourceCommit": other}, "does not pass the documented check"),
                 "inventory": ({"inventorySha256": "e" * 64}, "and the list has " + "e" * 64)}
        for name, (change, text) in lists.items():
            with self.subTest(name):
                self.releases([{**self.entry, **change}])
                status, output = self.watch()
                self.assertEqual(status, 1, output)
                self.assertIn(text, output)
        self.releases([self.entry])
        for state in ({"draft": False, "immutable": False}, {"draft": True, "immutable": True}, {"draft": False}):
            with self.subTest(state):
                self.release(**state)
                self.assertIn("not published and immutable", self.watch()[1])
        self.release(draft=False, immutable=True)
        (self.base / "attested").write_text("")
        status, output = self.watch()
        self.assertEqual(status, 1)
        self.assertIn("does not pass the documented check", output)
        self.attest()
        self.assertEqual(self.watch()[0], 0)

    def test_a_moved_tag_fails(self):
        self.push(f"{self.package}:refs/heads/plugin-dist")
        same_files = self.git("commit-tree", f"{self.package}^{{tree}}", "-m", "other", cwd=self.work)
        self.push(f"{same_files}:refs/tags/{TAG}")
        self.assertIn(f"the tag of {VERSION} is at {same_files}", self.watch()[1])
        self.push(f"{self.commit({'added': 'x'})}:refs/tags/{TAG}")
        self.assertIn("does not pass the documented check", self.watch()[1])

    def test_a_deleted_release_or_branch_fails_and_is_not_a_missing_answer(self):
        self.push(f"{self.package}:refs/heads/plugin-dist")
        (self.base / "release.json").unlink()
        status, output = self.watch()
        self.assertEqual(status, 1, output)
        self.assertIn(f"FAILED: GitHub has no releases/tags/{TAG}", output)
        self.push(":refs/heads/plugin-dist")
        status, output = self.watch()
        self.assertEqual(status, 1, output)
        self.assertIn("FAILED: GitHub has no git/ref/heads/plugin-dist", output)

    def test_a_failed_download_in_the_documented_check_is_shown_as_a_possible_reason(self):
        self.push(f"{self.package}:refs/heads/plugin-dist")
        (self.base / "offline").touch()
        status, output = self.watch(GITHUB_ACTIONS="true")
        self.assertEqual(status, 1, output)
        self.assertIn(f"::error title=plugin-dist::FAILED: {VERSION} does not pass the documented check, or GitHub did not answer during it", output)
        self.assertIn("error connecting to api.github.com", output)

    def test_no_answer_and_a_wrong_list_are_not_a_pass(self):
        (self.base / "bin/gh").write_text("#!/bin/sh\necho offline >&2\nexit 1\n")
        status, output = self.watch(GITHUB_ACTIONS="true")
        self.assertEqual(status, 2)
        self.assertIn("::error title=plugin-dist::NOT CHECKED", output)
        self.stand_in(GH)
        until = {"version": "0.1.0-alpha.9", "commit": self.old, "last_day": "9999-12-31"}
        wrong = [([], {}), ([self.entry], {"until_first_attested": until}), ([], {"until_first_attested": {**until, "last_day": "2027-02-30"}}),
                 ([], {"until_first_attested": {**until, "commit": "develop"}}), ([{**self.entry, "record": "docs/none.md"}], {}),
                 ([{**self.entry, "version": "1.0.0; true"}], {}), ([{**self.entry, "withdrawn": "no"}], {}),
                 ([{name: value for name, value in self.entry.items() if name != "inventorySha256"}], {})]
        for attested, more in wrong:
            with self.subTest(attested=attested, more=more):
                self.releases(attested, **more)
                status, output = self.watch()
                self.assertEqual(status, 2, output)
                self.assertIn("plugin-releases.json", output)

    def move(self):
        script = shell_block(RUNBOOK, "move")
        for name, value in (("CHECKOUT", self.checkout), ("REMOTE", URL), ("VERSION", VERSION)):
            script, count = re.subn(rf"\b{name}=<[^>]*>", f"{name}={value}", script)
            self.assertEqual(count, 1)
        self.assertNotIn("=<", script)
        return self.bash(script)

    def test_step_9_moves_the_branch_to_the_checked_release(self):
        # The branch is the parent of the release, as step 5 makes it.
        status, output = self.move()
        self.assertEqual(status, 0, output)
        self.assertEqual(self.tip(), self.package)
        self.assertIn("plugin-dist is the attested release", output)

    def test_step_9_compares_the_branch_after_the_push(self):
        added = self.commit({"added": "x\n"})
        self.git("checkout", "-q", "--detach", self.package, cwd=self.work)
        (self.work / "plugins/agent-braid/launch").chmod(0o755)
        mode = self.commit({})
        self.push(f"{added}:refs/heads/added", f"{mode}:refs/heads/mode")
        hook = self.base / "remote.git/hooks/post-receive"
        hook.parent.mkdir(exist_ok=True)
        # The inventory does not have the executable bits, so only the last command of the step finds the second change.
        for commit, reason in ((added, "  ./added"), (mode, "its files are not those of an attested release")):
            with self.subTest(reason):
                self.push(f"{self.old}:refs/heads/plugin-dist")
                hook.write_text(f"#!/bin/sh\ngit update-ref refs/heads/plugin-dist {commit}\n")
                hook.chmod(0o755)
                status, output = self.move()
                hook.unlink()
                self.assertEqual(self.tip(), commit)
                self.assertNotEqual(status, 0, output)
                self.assertIn(reason, output)
                self.assertNotIn("plugin-dist is the attested release", output)

    def test_step_9_stops_before_the_push(self):
        def not_attested(): (self.base / "attested").write_text("")
        def other_tag(): self.push(f"{self.commit({'added': 'x'})}:refs/tags/{TAG}")
        def not_in_the_list(): self.pending()
        def not_merged(): self.push(f"{self.old}:refs/heads/develop")
        def changed_checkout(): (self.checkout / "docs/record.md").write_text("other\n")
        def not_immutable(): self.release(draft=False, immutable=False)
        stops = {not_attested: "does not pass the documented check", not_immutable: "not published and immutable", changed_checkout: None, not_merged: None,
                 not_in_the_list: "has not exactly one entry", other_tag: "does not pass the documented check"}
        for change, reason in stops.items():
            with self.subTest(change.__name__):
                change()
                status, output = self.move()
                self.assertNotEqual(status, 0, output)
                self.assertEqual(output, "") if reason is None else self.assertIn(reason, output)
                self.assertEqual(self.tip(), self.old)
                self.git("checkout", "-q", "-f", "HEAD", cwd=self.checkout)
                self.attest()
                self.release(draft=False, immutable=True)
                self.releases([self.entry])
                self.push(f"refs/tags/{TAG}")
        self.assertEqual(self.move()[0], 0)

    def test_step_9_refuses_a_branch_that_is_not_behind_the_release(self):
        ahead = self.commit({"added": "x\n"})
        self.push(f"{ahead}:refs/heads/plugin-dist")
        self.assertNotEqual(self.move()[0], 0)
        self.assertEqual(self.tip(), ahead)

    def test_step_10_returns_only_to_the_commit_of_the_record(self):
        self.push(f"{self.commit({'bad': 'x'})}:refs/heads/plugin-dist")
        bad = self.tip()

        def back(commit):
            script = shell_block(RUNBOOK, "return")
            for name, value in (("REMOTE", URL), ("GOOD", TAG), ("GOOD_COMMIT", commit), ("PUBLISHER_EMAIL", "x@example.invalid")):
                script = re.sub(rf"\b{name}=(agent-braid--v)?<[^>]*>", f"{name}={value}", script)
            return self.bash(script)[0]
        self.assertNotEqual(back(bad), 0)
        self.assertEqual(self.tip(), bad)
        self.assertEqual(back(self.package), 0)
        self.assertEqual(self.tip("refs/heads/plugin-dist^"), bad)
        self.assertEqual(self.watch()[0], 0)


class RunbookTests(World):
    # The answers of GitHub are files. jq does the filter that gh does itself.
    API = '#!/bin/sh\nfile="$WORLD/${2%%\\?*}.json"\n[ "$1 $3" = "api --jq" ] && [ -f "$file" ] && exec jq -r "$4" "$file"\nexit 1\n'
    RELEASE = '''#!/bin/sh
echo "$*" >> "$WORLD/calls"
case "$1 $2" in
  "release create") mkdir "$WORLD/assets"; cp "$4" "$5" "$WORLD/assets"; [ -z "$DAMAGE" ] || echo x >> "$WORLD/assets/$DAMAGE" ;;
  "release download") cp "$WORLD"/assets/* "$5" ;;
  "release edit") ;;
  "release view") case "$*" in *--jq*) echo "$IMMUTABLE" ;; esac ;;
  *) exit 2 ;;
esac
'''

    def setting(self, kind, name, *rules, **more):
        return {"target": kind, "enforcement": "active", "bypass_actors": [], "conditions": {"ref_name": {"include": [name], "exclude": []}},
                "rules": [{"type": rule} for rule in rules], **more}

    def settings(self, rulesets, immutable='{"enabled": true}'):
        where = self.base / "repos" / REPO
        shutil.rmtree(self.base / "repos", ignore_errors=True)
        (where / "rulesets").mkdir(parents=True)
        # As GitHub does it: the list has no rules, only the answer for one ruleset has them.
        (where / "rulesets.json").write_text(json.dumps([{"id": number, "target": one["target"], "enforcement": one["enforcement"]}
                                                         for number, one in enumerate(rulesets, 7)]))
        for number, one in enumerate(rulesets, 7):
            (where / f"rulesets/{number}.json").write_text(json.dumps({"id": number, **one}))
        if immutable:
            (where / "immutable-releases.json").write_text(immutable)
        self.stand_in(self.API)
        return self.bash(shell_block(RUNBOOK, "settings"))

    @unittest.skipUnless(shutil.which("jq"), "needs jq")
    def test_step_4_stops_without_each_setting_of_the_owner(self):
        tags = self.setting("tag", "refs/tags/agent-braid--v*", "update", "deletion")
        branch = self.setting("branch", "refs/heads/plugin-dist", "deletion", "non_fast_forward")
        self.assertEqual(self.settings([branch, tags]), (0, "the settings are there\n"))
        refused = {
            "nothing": ([], '{"enabled": false}'), "immutable off": ([tags, branch], '{"enabled": false}'), "no answer": ([tags, branch], None),
            "no ruleset for the tags": ([branch], '{"enabled": true}'), "no ruleset for the branch": ([tags], '{"enabled": true}')}
        for name, change in {
                "disabled": {"enforcement": "disabled"}, "an exception for somebody": {"bypass_actors": [{"actor_id": 5}]}, "exceptions not shown": {"bypass_actors": None},
                "an excluded tag": {"conditions": {"ref_name": {"include": ["refs/tags/agent-braid--v*"], "exclude": ["refs/tags/agent-braid--v1*"]}}},
                "other tags": {"conditions": {"ref_name": {"include": ["refs/tags/v*"], "exclude": []}}}, "one rule": {"rules": [{"type": "deletion"}]}}.items():
            refused[name] = ([{**tags, **change}, branch], '{"enabled": true}')
        for name, (rulesets, immutable) in refused.items():
            with self.subTest(name):
                status, output = self.settings(rulesets, immutable)
                self.assertEqual(status, 1, output)
                self.assertIn("STOP: ", output)

    @unittest.skipUnless(shutil.which("jq"), "needs jq")
    def test_the_commands_for_the_owner_make_what_step_4_asks(self):
        made = [json.loads(text) for text in re.findall(r"<<'JSON'\n(.*?)\nJSON\n", RUNBOOK, re.S)]
        self.assertEqual(len(made), 2)
        self.assertEqual(self.settings(made), (0, "the settings are there\n"))

    def publish(self, damage="", immutable="true"):
        shutil.rmtree(self.base / "assets", ignore_errors=True)
        (self.base / "calls").unlink(missing_ok=True)
        (self.base / "build-source").mkdir(exist_ok=True)
        (self.base / "build-source" / ARCHIVE).write_text("source\n")
        (self.base / INVENTORY).write_text("inventory\n")
        self.stand_in(self.RELEASE)
        self.env.update(DAMAGE=damage, IMMUTABLE=immutable)
        script = re.sub(r"VERSION=<.*", f"VERSION={VERSION} NOTES=notes.md BUILD={self.base}/build", shell_block(RUNBOOK, "publish"), count=1)
        status, output = self.bash(script)
        return status, output, (self.base / "calls").read_text()

    def test_step_7_publishes_a_draft_only_after_its_assets_were_compared(self):
        status, output, calls = self.publish()
        self.assertEqual(status, 0, output)
        self.assertIn("the release is published and immutable", output)
        order = [line.split()[1] for line in calls.splitlines()]
        self.assertEqual(order, ["create", "download", "edit", "view", "view"])
        self.assertIn(" --draft ", calls.splitlines()[0])
        self.assertIn("--draft=false", calls.splitlines()[2])
        for name in (ARCHIVE, INVENTORY, "third"):
            with self.subTest(name):
                status, _, calls = self.publish(damage=name)
                self.assertNotEqual(status, 0)
                self.assertNotIn("release edit", calls)
        status, output, _ = self.publish(immutable="false")
        self.assertEqual(status, 1)
        self.assertIn("STOP: the release is not immutable", output)
        self.assertNotRegex(RUNBOOK, r"(?m)^gh release upload|^  *gh release upload")


class RepositoryTests(unittest.TestCase):
    def test_the_list_of_this_repository_is_valid(self):
        channel.load()

    def test_the_last_day_still_passes_and_the_next_one_fails(self):
        commit = "a" * 40
        data = {"attested": [], "until_first_attested": {"version": "0.1.0-alpha.9", "commit": commit, "last_day": "2027-02-28"}}
        with mock.patch.object(channel, "api", return_value={"object": {"sha": commit}}):
            clean, text = channel.check(data, date(2027, 2, 28), Path("unused"))
            self.assertFalse(clean)
            self.assertIn("NOT ATTESTED", text)
            with self.assertRaisesRegex(channel.Failed, "after 2027-02-28"):
                channel.check(data, date(2027, 3, 1), Path("unused"))

    def test_the_workflow_only_reads_and_has_no_secret(self):
        self.assertIn("\npermissions:\n  contents: read\n  attestations: read\n\njobs:\n", WORKFLOW)
        self.assertEqual(WORKFLOW.count("permissions:"), 1)
        self.assertNotIn("write", WORKFLOW)
        self.assertNotIn("secrets.", WORKFLOW)
        self.assertNotIn("continue-on-error", WORKFLOW)
        self.assertNotIn("pull_request", WORKFLOW)
        self.assertIn("  schedule:\n    - cron: ", WORKFLOW)
        self.assertIn("\n    if: ${{ github.ref == 'refs/heads/develop' }}\n", WORKFLOW)
        uses = re.findall(r"uses: (\S+)", WORKFLOW)
        self.assertTrue(uses and all(re.fullmatch(r"actions/[a-z-]+@[0-9a-f]{40}", action) for action in uses))
        self.assertTrue(WORKFLOW.endswith("        run: python3 -B scripts/check_plugin_channel.py\n"))


if __name__ == "__main__":
    unittest.main()
