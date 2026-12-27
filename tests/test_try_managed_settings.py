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
  "plugin disable agent-braid@agent-braid --scope user") cp "$HOME/after" "$HOME/plugins" ;;
  "plugin install agent-braid@agent-braid --scope user") cat "$HOME/install"; exit 1 ;;
  "plugin details agent-braid") cat "$HOME/details" ;;
  "plugin marketplace add https:"*) ;;
  "plugin marketplace list --json") cat "$HOME/marketplaces" ;;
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
        with mock.patch.object(module, "refusal", return_value="no"), mock.patch.object(module.subprocess, "run") as run:
            status, record = outcome()
        self.assertFalse(run.called)  # `assert_not_called` would print the environment of the call
        self.assertEqual((status, record["status"], record["error"]), (2, "could not run", "RuntimeError: refused: no"))


def outcome():
    """The exit status and the record of the script."""
    with tempfile.TemporaryDirectory() as directory, contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()):
        output = Path(directory) / "record.json"
        status = module.main(["--claude", "claude", "--output", str(output)])
        return status, json.loads(output.read_text(encoding="utf-8"))


class Status(unittest.TestCase):
    """The three results of the script, without a host: nothing is deployed and no command runs."""

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        for patch in (mock.patch.object(module, "refusal", return_value=None), mock.patch.object(module, "deploy"),
                      mock.patch.dict(module.os.environ, {"RUNNER_TEMP": temporary.name}),
                      mock.patch.object(module.Trial, "install_before"), mock.patch.object(module.Trial, "run", return_value=(0, "1.2.3")),
                      mock.patch.object(module.Trial, "invalid", side_effect=[True, *[False] * 50]),
                      mock.patch.object(module.Trial, "fact", return_value="as the guide says"),
                      mock.patch.object(module.Trial, "observe", return_value={}), mock.patch.object(module, "compare", return_value=[])):
            patch.start()
            self.addCleanup(patch.stop)

    def test_the_guide_agrees(self):
        status, record = outcome()
        self.assertEqual((status, record["status"], record["differences"]), (0, "agrees", []))
        self.assertEqual(set(record["facts"]), set(module.FACTS))

    def test_the_guide_differs(self):
        module.compare.return_value = ["one"]
        status, record = outcome()
        self.assertEqual((status, record["status"], record["differences"]), (1, "differs", ["one"]))

    def test_what_stops_the_trial_is_not_a_difference(self):
        late = module.subprocess.TimeoutExpired("claude", 900)
        for name, change in (("install_before", {"side_effect": RuntimeError("no network")}), ("observe", {"side_effect": late}),
                             ("invalid", {"side_effect": None, "return_value": False})):
            with self.subTest(name), mock.patch.object(module.Trial, name, **change):
                status, record = outcome()
                self.assertEqual((status, record["status"]), (2, "could not run"))
                self.assertTrue(record["error"])
                self.assertNotIn("differences", record)
                module.deploy.assert_called_with("", None)
        with mock.patch.object(module, "read_guide", side_effect=ValueError("the section has no example")):
            self.assertEqual(outcome()[0], 2)


class Guide(unittest.TestCase):
    def test_every_example_has_a_row_and_real_releases(self):
        examples, messages = module.read_guide(GUIDE)
        self.assertEqual([example["name"] for example in examples[:5]], ["no file", "allow", "install", "block", "server"])
        self.assertEqual({key for example in examples if example["file"] == "managed-settings.json" for key in example["content"] or ()}, {
            "strictKnownMarketplaces", "extraKnownMarketplaces", "enabledPlugins", "blockedMarketplaces", "allowManagedHooksOnly",
            "allowedMcpServers"})
        self.assertEqual([example["content"] for example in examples if example["file"] == "managed-mcp.json"], [{"mcpServers": {}}])
        self.assertNotRegex(json.dumps([example["content"] for example in examples]), r"<|alpha\.(?!(?:9|10)\b)")
        self.assertEqual(set(messages.values()), {"strictKnownMarketplaces", "extraKnownMarketplaces", "enabledPlugins", "blockedMarketplaces"})
        # Without a managed file everything works: a refusal in another row comes from its file.
        self.assertEqual(set(examples[0]["expected"].values()), {"yes"})

    def test_a_guide_that_cannot_be_compared_is_an_error(self):
        for old, new in (("<!-- managed: block -->\n", ""), ("| allow | yes |", "| allow | perhaps |"), ("| allow | yes |", "| other | yes |"),
                         ("| Its server | Before: loads |", "| Before: loads | Its server |"),
                         (next(line for line in GUIDE.splitlines(True) if line.startswith("| block |")), "")):
            with self.subTest(new=new), self.assertRaises(ValueError):
                self.assertIn(old, GUIDE)
                module.read_guide(GUIDE.replace(old, new, 1))

    def test_a_guide_that_lost_a_row_is_an_error(self):
        rows = module.after(GUIDE, "<!-- managed results -->\n", "\n\n").splitlines(True)[2:]
        for number, row in enumerate(rows):
            with self.subTest(row=row[:60]), self.assertRaises(ValueError):
                module.read_guide(GUIDE.replace(row, "", 1))
            with self.subTest(twice=row[:60]), self.assertRaises(ValueError):
                module.read_guide(GUIDE.replace(row, rows[number - 1], 1))
        # The row without a file is what the others are compared with: another file in its place is an error too.
        with self.assertRaisesRegex(ValueError, "'no file' among them"):
            module.read_guide(GUIDE.replace("| no file |", '| `{"cleanupPeriodDays": 30}` |', 1))

    def test_a_guide_with_nothing_to_compare_is_an_error(self):
        section = module.after(GUIDE, "\n## Managed settings\n", "\n## ")
        rows = module.after(section, "<!-- managed results -->\n", "\n\n").splitlines(True)
        messages = module.after(section, "<!-- managed messages -->\n", "\n\n")
        for name, text in (("has no example", re.sub(r"<!-- managed: [a-z]+ -->\n```json\n.*?```\n", "", section, flags=re.S)),
                           ("has no row", section.replace("".join(rows[2:]), "\n")),
                           ("has no message", section.replace(messages, "")),
                           ("has no message", section.replace("not in the allowed marketplace list`: `strict", "not in the allowed marketplace list`: strict")),
                           ("has no <!-- managed messages", section.replace("<!-- managed messages -->\n", ""))):
            with self.subTest(name), self.assertRaisesRegex(ValueError, name):
                module.read_guide(f"\n## Managed settings\n{text}\n## Next\n")
        with self.assertRaisesRegex(ValueError, "has no ## Managed settings"):
            module.read_guide("# Another page\n")

    def test_each_fact_outside_the_table_is_in_the_guide(self):
        for fact, sentence in module.FACTS.items():
            end = sentence[-12:]
            with self.subTest(fact), self.assertRaisesRegex(ValueError, fact):
                self.assertIn(end, GUIDE)
                module.read_guide(GUIDE.replace(end, "something else."))

    def test_a_quoted_message_has_free_parts(self):
        message = "Marketplace source '<source>' is blocked by enterprise policy."
        self.assertTrue(module.quoted(message, "✘ Failed: Marketplace source 'git:x@y' is\nblocked by enterprise policy."))
        self.assertFalse(module.quoted(message, "Marketplace source 'git:x@y' (github.com) is blocked by enterprise policy."))


class Comparison(unittest.TestCase):
    def setUp(self):
        self.examples, self.messages = module.read_guide(GUIDE)
        for example in self.examples:
            example.update(observed=dict(example["expected"]), commands=[], invalid=False)
        self.facts = dict.fromkeys(module.FACTS, "as the guide says")
        for message, setting in self.messages.items():
            example = next(example for example in self.examples if setting in (example["content"] or ()))
            example["commands"].append({"exit": 1, "output": re.sub("<[^>]+>", "x", message) + " or managed settings"})
        self.compare = lambda examples=self.examples, messages=self.messages, facts=self.facts: module.compare(examples, messages, facts)

    def test_the_same_results_agree(self):
        self.assertEqual(self.compare(), [])

    def test_each_difference_is_reported(self):
        for number, example in enumerate(self.examples):
            for column in module.COLUMNS:
                examples = copy.deepcopy(self.examples)
                examples[number]["observed"][column] = "failed with exit 1"
                self.assertEqual(len(self.compare(examples)), 1, (example["name"], column))
        for change in ({"invalid": True}, {"commands": [{"exit": 1, "output": "something else, by enterprise policy"}]},
                       {"commands": [{"exit": 0, "output": "", "errors": ["unknown error"]}]}):
            examples = copy.deepcopy(self.examples)
            examples[0].update(change)
            self.assertEqual(len(self.compare(examples)), 1, change)
        self.assertEqual(len(self.compare(messages={**self.messages, "never printed": "enabledPlugins"})), 1)
        for fact in self.facts:
            self.assertEqual(len(self.compare(facts={**self.facts, fact: "exit 0: installed"})), 1, fact)

    def test_a_message_belongs_to_its_setting(self):
        message, setting = next(iter(self.messages.items()))
        examples = copy.deepcopy(self.examples)
        other = next(example for example in examples if setting not in (example["content"] or ()))
        other["commands"] = [*other["commands"], {"exit": 1, "output": re.sub("<[^>]+>", "x", message)}]
        self.assertEqual(len(self.compare(examples)), 1)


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

    def test_turned_off_needs_a_plugin_that_is_off(self):
        row = {"id": module.PLUGIN, "enabled": True}
        for after, expected in (([{**row, "enabled": False}], "yes"), ([row], "accepted"), ([], "accepted")):
            (self.trial.home / "after").write_text(json.dumps(after), encoding="utf-8")
            self.assertTrue(self.trial.turned_off().startswith(expected), after)
        (self.trial.home / "after").write_text("not JSON", encoding="utf-8")
        self.assertTrue(self.trial.turned_off().startswith("accepted"))
        (self.trial.home / "after").unlink()
        self.assertEqual(self.trial.turned_off(), "failed with exit 1")

    def test_an_installation_that_the_list_does_not_show_is_a_difference(self):
        answers = {"fresh": None, "asked": "yes", "server": "no", "turned_off": "yes"}
        for listed, expected in (("no", "install yes, listed no"), ("yes", "yes")):
            with contextlib.ExitStack() as stack:
                for name, answer in {**answers, "plugin": listed}.items():
                    stack.enter_context(mock.patch.object(self.trial, name, return_value=answer))
                self.assertEqual(self.trial.observe()["Install"], expected)

    def test_the_facts_outside_the_table(self):
        marketplaces = json.dumps([{"name": "agent-braid", "ref": module.COMMIT}])
        cases = (("install by name", "install", f"Failed: {module.NOT_ADDED} To add it, run", "Could not resolve host: github.com"),
                 ("no hook", "details", "Component inventory\n  Hooks (0)\n", "Component inventory\n  Hooks (1)\n"),
                 ("full commit", "marketplaces", marketplaces, marketplaces.replace(module.COMMIT, "develop")))
        self.assertEqual([case[0] for case in cases], list(module.FACTS))
        with mock.patch.object(module, "deploy") as deploy, mock.patch.object(self.trial, "fresh"):
            for name, file, right, wrong in cases:
                with self.subTest(name):
                    (self.trial.home / file).write_text(right, encoding="utf-8")
                    self.assertEqual(self.trial.fact(name, {}), "as the guide says")
                    (self.trial.home / file).write_text(wrong, encoding="utf-8")
                    self.assertTrue(self.trial.fact(name, {}).startswith("exit "))
        self.assertTrue(deploy.called)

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
        push, request = (re.findall(r'"(.+)"', paths) for paths in re.findall(r"^    paths:\n((?:      - .+\n)+)", self.TEXT, re.M))
        self.assertRegex(self.TEXT, r"\n  push:\n(    .+\n)+  pull_request:\n    paths:\n")
        self.assertEqual(push, request)
        self.assertEqual(push, ["docs/pilot/ADMIN_GUIDE.md", "scripts/try_managed_settings.py", ".github/workflows/pilot-managed-settings.yml"])
        for path in push:
            self.assertTrue((ROOT / path).is_file(), path)
        self.assertIn("runs-on: ubuntu-24.04\n", self.TEXT)

    def test_the_guide_names_the_version_that_is_installed(self):
        version = re.search(r"CLAUDE_VERSION: (\S+)", self.TEXT).group(1)
        self.assertIn(f"Claude Code {version} on Ubuntu 24.04", GUIDE)


if __name__ == "__main__":
    unittest.main()
