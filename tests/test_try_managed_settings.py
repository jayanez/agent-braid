# SPDX-License-Identifier: AGPL-3.0-only
"""The trial of the managed settings: it refuses a real machine, reads the guide, and a difference makes it fail.

Nothing here starts Claude Code or writes a managed file: the host is a small script, and the policy is never deployed.
"""
import contextlib
import copy
import io
import json
import re
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from scripts import try_managed_settings as module

ROOT = Path(__file__).resolve().parents[1]
GUIDE = module.GUIDE.read_text(encoding="utf-8")
RUNNER = {"GITHUB_ACTIONS": "true", "RUNNER_ENVIRONMENT": "github-hosted", "RUNNER_TEMP": "/tmp/runner"}
HOST = """#!/bin/sh
case "$*" in
  "plugin marketplace add allowed") echo "Successfully added marketplace" ;;
  "plugin marketplace add refused") echo "Marketplace source 'x' is blocked by enterprise policy."; exit 1 ;;
  "plugin marketplace add offline") echo "Could not resolve host: github.com"; exit 1 ;;
  "plugin list --json") cat "$HOME/plugins" ;;
  "mcp list") cat "$HOME/servers" ;;
  *) exit 9 ;;
esac
"""


class Refusal(unittest.TestCase):
    def test_only_a_github_hosted_linux_runner_without_a_policy(self):
        with tempfile.TemporaryDirectory() as directory:
            there, absent = Path(directory), Path(directory) / "absent"
            self.assertIsNone(module.refusal(RUNNER, "Linux", absent))
            self.assertIn("Linux", module.refusal(RUNNER, "Darwin", absent))
            self.assertIn("never overwritten", module.refusal(RUNNER, "Linux", there))
            for name, value in (("GITHUB_ACTIONS", ""), ("RUNNER_ENVIRONMENT", "self-hosted"), ("RUNNER_TEMP", "")):
                self.assertIn("runner", module.refusal({**RUNNER, name: value}, "Linux", absent), name)

    def test_a_refused_machine_is_not_touched(self):
        with mock.patch.object(module, "refusal", return_value="no"), mock.patch.object(module.subprocess, "run") as run, \
                contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(module.main(["--claude", "claude", "--output", "record.json"]), 2)
        run.assert_not_called()


class Guide(unittest.TestCase):
    def test_every_example_has_a_row_and_real_releases(self):
        examples, messages = module.read_guide(GUIDE)
        self.assertEqual([example["name"] for example in examples[:5]], ["no file", "allow", "install", "block", "server"])
        self.assertEqual({key for example in examples if example["file"] == "managed-settings.json" for key in example["content"] or ()}, {
            "strictKnownMarketplaces", "extraKnownMarketplaces", "enabledPlugins", "blockedMarketplaces", "allowManagedHooksOnly",
            "allowedMcpServers"})
        self.assertEqual([example["content"] for example in examples if example["file"] == "managed-mcp.json"], [{"mcpServers": {}}])
        self.assertNotRegex(json.dumps([example["content"] for example in examples]), r"<|alpha\.\d\d")
        self.assertTrue(messages)
        # Without a managed file everything works: a refusal in another row comes from its file.
        self.assertEqual(set(examples[0]["expected"].values()), {"yes"})

    def test_a_guide_that_cannot_be_compared_is_an_error(self):
        for old, new in (("<!-- managed: block -->\n", ""), ("| allow | yes |", "| allow | perhaps |"), ("| allow | yes |", "| other | yes |"),
                         ("| Its server | Before: loads |", "| Before: loads | Its server |"),
                         (next(line for line in GUIDE.splitlines(True) if line.startswith("| block |")), "")):
            with self.subTest(new=new), self.assertRaises(ValueError):
                self.assertIn(old, GUIDE)
                module.read_guide(GUIDE.replace(old, new, 1))

    def test_a_quoted_message_has_free_parts(self):
        message = "Marketplace source '<source>' is blocked by enterprise policy."
        self.assertTrue(module.quoted(message, "✘ Failed: Marketplace source 'git:x@y' is\nblocked by enterprise policy."))
        self.assertFalse(module.quoted(message, "Marketplace source 'git:x@y' (github.com) is blocked by enterprise policy."))


class Comparison(unittest.TestCase):
    def setUp(self):
        self.examples, self.messages = module.read_guide(GUIDE)
        for example in self.examples:
            example.update(observed=dict(example["expected"]), commands=[], invalid=False)
        self.examples[1]["commands"] = [{"exit": 1, "output": re.sub("<[^>]+>", "x", message) + " managed settings"}
                                        for message in self.messages if module.REFUSED.search(message)]
        self.examples[2]["commands"] = [{"exit": 0, "output": "", "errors": [message]}
                                        for message in self.messages if not module.REFUSED.search(message)]

    def test_the_same_results_agree(self):
        self.assertEqual(module.compare(self.examples, self.messages), [])

    def test_each_difference_is_reported(self):
        for number, example in enumerate(self.examples):
            for column in module.COLUMNS:
                examples = copy.deepcopy(self.examples)
                examples[number]["observed"][column] = "failed with exit 1"
                self.assertEqual(len(module.compare(examples, self.messages)), 1, (example["name"], column))
        for change in ({"invalid": True}, {"commands": [{"exit": 1, "output": "something else, by enterprise policy"}]},
                       {"commands": [{"exit": 0, "output": "", "errors": ["unknown error"]}]}):
            examples = copy.deepcopy(self.examples)
            examples[0].update(change)
            self.assertEqual(len(module.compare(examples, self.messages)), 1, change)
        self.assertEqual(len(module.compare(self.examples, [*self.messages, "never printed"])), 1)


class Observation(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        host = Path(temporary.name) / "claude"
        host.write_text(HOST, encoding="utf-8")
        host.chmod(0o755)
        self.trial = module.Trial(host, Path(temporary.name) / "work")
        self.trial.fresh()

    def test_only_a_policy_message_is_a_refusal(self):
        answers = [self.trial.asked("plugin", "marketplace", "add", source) for source in ("allowed", "refused", "offline")]
        self.assertEqual(answers, ["yes", "no", "failed with exit 1"])

    def test_plugin_and_server(self):
        row = {"id": module.PLUGIN, "enabled": True}
        for rows, expected in (([row], "yes"), ([{**row, "enabled": False}], "no"), ([{**row, "errors": ["blocked"]}], "no"), ([], "no")):
            (self.trial.home / "plugins").write_text(json.dumps(rows), encoding="utf-8")
            self.assertEqual(self.trial.plugin(), expected)
        (self.trial.home / "plugins").write_text("not JSON", encoding="utf-8")
        self.assertTrue(self.trial.plugin().startswith("failed"))
        name = "plugin:agent-braid:agent-braid: launch - "
        for text, expected in ((name + "✔ Connected", "yes"), ("No MCP servers configured.", "no"), (name + "✘ Failed to connect", "failed")):
            (self.trial.home / "servers").write_text(text + "\n", encoding="utf-8")
            self.assertTrue(self.trial.server().startswith(expected), text)


class Workflow(unittest.TestCase):
    TEXT = (ROOT / ".github/workflows/pilot-managed-settings.yml").read_text(encoding="utf-8")

    def test_it_has_no_secret_and_only_reads(self):
        self.assertIn("\npermissions:\n  contents: read\n\n", self.TEXT)
        self.assertNotRegex(self.TEXT, r"secrets\.|github\.token|ANTHROPIC|claude -p")
        for action in re.findall(r"uses: (\S+)", self.TEXT):
            self.assertRegex(action, r"@[0-9a-f]{40}$")

    def test_it_starts_when_one_of_its_files_changes(self):
        for path in re.findall(r'^ +- "([^"*]+)"$', self.TEXT, re.M):
            self.assertTrue((ROOT / path).is_file(), path)
        self.assertIn("runs-on: ubuntu-24.04\n", self.TEXT)

    def test_the_guide_names_the_version_that_is_installed(self):
        version = re.search(r"CLAUDE_VERSION: (\S+)", self.TEXT).group(1)
        self.assertIn(f"Claude Code {version} on Ubuntu 24.04", GUIDE)


if __name__ == "__main__":
    unittest.main()
