# SPDX-License-Identifier: AGPL-3.0-only
"""The pilot kit names only commands that exist, and its example answers are what the product prints.

Documentation check only: it starts no host, installs nothing and is no evidence that a pilot took place.
"""
import contextlib
import io
import json
import os
import re
import shlex
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from agent_braid import cli, plugin_cli, units

ROOT = Path(__file__).resolve().parents[1]
KIT = sorted((ROOT / "docs" / "pilot").glob("*.md"))
GUIDE = ROOT / "docs" / "pilot" / "GUIDE.md"
PENDING = "pending the published build"
LINK = re.compile(r"\[[^\]]*\]\(([^)\s]+)\)")
BLOCK = re.compile(r"^```(sh|json)\n(.*?)^```$", re.S | re.M)
EXAMPLE = re.compile(r"<!-- example: (\w+) -->\n```text\n(.*?)```\n", re.S)


def blocks(language):
    """(file name, text before the block, body) of every block of one language in the kit."""
    for path in KIT:
        text = path.read_text(encoding="utf-8")
        for found in BLOCK.finditer(text):
            if found.group(1) == language:
                yield path.name, text[:found.start()], found.group(2)


def commands():
    """Every command line of the kit without its comment, as (file name, words)."""
    for name, _, body in blocks("sh"):
        for line in body.splitlines():
            for part in line.split(" && "):
                if words := shlex.split(part, comments=True):
                    yield name, words


def anchors(path):
    headings = re.findall(r"^#+ (.+)$", path.read_text(encoding="utf-8"), re.M)
    return {re.sub(r"[^\w\- ]", "", heading.lower()).replace(" ", "-") for heading in headings}


class PilotCommands(unittest.TestCase):
    def test_agent_braid_commands_parse(self):
        seen = set()
        for name, words in commands():
            if words[0] != "$AB":
                continue
            with self.subTest(file=name, command=" ".join(words)):
                errors = io.StringIO()
                with mock.patch("agent_braid.plugin_cli.run", return_value=0) as plugin, \
                        mock.patch("agent_braid.tooling_telemetry_cli.run", return_value=0) as telemetry, \
                        contextlib.redirect_stderr(errors):
                    try:
                        cli.main(words[1:])
                    except SystemExit:
                        self.fail(errors.getvalue())
                self.assertEqual(plugin.call_count + telemetry.call_count, 1)
            seen.add(tuple(words[1:3]))
        self.assertEqual(seen, {("plugin", "register"), ("plugin", "delete-data"), ("plugin", "doctor"), ("plugin", "workspaces"),
                                ("plugin", "setup"), ("telemetry", "report"), ("telemetry", "export")})

    def test_installer_and_scripts_exist(self):
        usage = subprocess.run(["sh", str(ROOT / "install.sh"), "--help"], capture_output=True, text=True, timeout=60).stdout
        found = 0
        for name, words in commands():
            if words[0] == "curl":
                self.assertTrue((ROOT / words[2].split("/develop/")[1]).is_file(), words)
            if words[:2] == ["sh", "agent-braid-install.sh"]:
                found += 1
                for option in (word for word in words if word.startswith("--")):
                    self.assertIn(f"[{option}", usage, name)
            for script in (word for word in words if word.startswith("scripts/")):
                found += 1
                source = (ROOT / script).read_text(encoding="utf-8")
                for option in (word for word in words[words.index(script):] if word.startswith("--")):
                    self.assertTrue(f"'{option}'" in source or f'"{option}"' in source, f"{script} {option}")
        self.assertEqual(found, 4)

    def test_host_commands_are_the_ones_the_product_prints(self):
        known = {part for command in plugin_cli._host_commands("claude").values() for part in command.split(" && ")}
        known.add("claude plugin disable agent-braid@agent-braid --scope user")
        found = {" ".join(words) for _, words in commands() if words[0] == "claude"}
        self.assertEqual(len(found), 3)
        self.assertLessEqual(found, known)

    def test_managed_settings_name_this_marketplace(self):
        source = {"source": "git", "url": "https://github.com/jayanez/agent-braid.git", "ref": "<tag>"}
        self.assertIn(source["url"], (ROOT / "install.sh").read_text(encoding="utf-8"))
        allow, install, block = (json.loads(body) for _, _, body in blocks("json"))
        self.assertEqual(allow, {"strictKnownMarketplaces": [source]})
        self.assertEqual(install["extraKnownMarketplaces"], {"agent-braid": {"source": source, "autoUpdate": False}})
        self.assertEqual([install["enabledPlugins"], block["enabledPlugins"]],
                         [{plugin_cli._PLUGIN: True}, {plugin_cli._PLUGIN: False}])

    def test_steps_that_need_the_published_build_say_so(self):
        """While the kit has the placeholder <tag>, every step on the tag, on Claude Code or on its cache has the mark."""
        if not any("<tag>" in body for _, _, body in blocks("sh")):
            self.skipTest("the kit names a published tag")
        for name, before, body in blocks("sh"):
            if re.search(r"<tag>|^claude |\.claude/plugins", body, re.M):
                with self.subTest(file=name, block=body):
                    self.assertIn(PENDING, " ".join((before[-250:] + body).lower().split()))


class PilotExamples(unittest.TestCase):
    def setUp(self):
        self.examples = dict(EXAMPLE.findall(GUIDE.read_text(encoding="utf-8")))

    def test_the_guide_has_the_three_uses(self):
        self.assertEqual(list(self.examples), ["branches", "worktree", "plan"])

    def test_branches_and_worktree(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory).resolve()
            shop = base / "shop"
            environment = {"PATH": os.environ["PATH"], "HOME": directory, "GIT_CONFIG_NOSYSTEM": "1", "PYTHONPATH": str(ROOT)}

            def git(*args):
                subprocess.run(["git", "-c", "user.name=Example", "-c", "user.email=example@example.invalid", *args],
                               cwd=shop, env=environment, check=True, capture_output=True, timeout=60)

            shop.mkdir()
            git("init", "-q", "-b", "main")
            for file in ("src/cart.py", "docs/guide.md"):
                (shop / file).parent.mkdir()
                (shop / file).write_text("start\n", encoding="utf-8")
            git("add", ".")
            git("commit", "-q", "-m", "Start")
            for branch, file in (("add-discount", "src/cart.py"), ("add-tax", "src/cart.py"), ("write-guide", "docs/guide.md")):
                git("switch", "-q", "-c", branch, "main")
                (shop / file).write_text(branch + "\n", encoding="utf-8")
                git("commit", "-q", "-am", branch)
            git("switch", "-q", "main")
            git("worktree", "add", "-q", "../shop-tax", "add-tax")
            (base / "shop-tax" / "docs" / "guide.md").write_text("not committed\n", encoding="utf-8")

            def answer(**sources):
                (base / "request.json").write_text(json.dumps({
                    "gitAnalysisRequestVersion": "0.1.0-alpha", "repository": str(shop), "baseRevision": "main",
                    "operations": [{"instanceId": name.replace("_", "-"), "attemptId": name, "dependencies": [],
                                    "uncertainPaths": [], "source": source} for name, source in sources.items()]}), encoding="utf-8")
                (base / "provenance.json").unlink(missing_ok=True)
                return subprocess.run(
                    [sys.executable, "-m", "agent_braid", "analyze-git", str(base / "request.json"), "--format", "text",
                     "--provenance-output", str(base / "provenance.json")],
                    cwd=shop, env=environment, capture_output=True, text=True, timeout=60).stdout

            def branch(name):
                return {"kind": "commit", "revision": name}

            self.assertIn(self.examples["branches"], answer(
                add_discount=branch("add-discount"), add_tax=branch("add-tax"), write_guide=branch("write-guide")))
            self.assertIn(self.examples["worktree"], answer(
                shop_tax={"kind": "worktree", "path": str(base / "shop-tax")}, write_guide=branch("write-guide")))

    def test_plan(self):
        def task(name, path, *dependencies):
            return {"id": name, "effects": [{"kind": "write", "resource": path}], "dependencies": list(dependencies)}

        request = units.construct({"unitsRequestVersion": "0.1.0-alpha", "units": [
            task("checkout", "src/cart.py"), task("discounts", "src/cart.py"),
            task("release-notes", "docs/notes.md", "discounts")]}, "0" * 32)["constructedRequest"]
        done = subprocess.run([sys.executable, "-m", "agent_braid", "analyze", "/dev/stdin", "--format", "text"], cwd=ROOT,
                              input=json.dumps(request), capture_output=True, text=True, timeout=60)
        self.assertIn(self.examples["plan"], done.stdout, done.stderr)


class PilotText(unittest.TestCase):
    def test_links_resolve(self):
        for path in KIT:
            for target in LINK.findall(path.read_text(encoding="utf-8")):
                if "://" in target:
                    continue
                file, _, anchor = target.partition("#")
                resolved = path.parent / file if file else path
                self.assertTrue(resolved.exists(), f"{path.name}: {target}")
                if anchor:
                    self.assertIn(anchor, anchors(resolved), f"{path.name}: {target}")

    def test_no_local_path_and_nothing_marked_as_done(self):
        self.assertEqual(len(KIT), 6)
        for path in KIT:
            text = path.read_text(encoding="utf-8")
            self.assertNotRegex(text, r"/Users/|/home/|/private/", path.name)
            self.assertNotIn("- [x]", text.lower(), path.name)


if __name__ == "__main__":
    unittest.main()
