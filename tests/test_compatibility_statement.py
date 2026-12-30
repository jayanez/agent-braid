# SPDX-License-Identifier: AGPL-3.0-only
"""AXM-10: the surfaces that docs/tooling/COMPATIBILITY.md lists are the ones the code has."""

from __future__ import annotations

import argparse
import contextlib
import copy
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

import jsonschema

from agent_braid import analysis, analyze_work_schema, cli, plugin_mcp, plugin_registry
from agent_braid import tooling_mcp as core
from agent_braid import tooling_telemetry
from scripts import build_native_plugin
from tests.test_spec069_schema_delivery import FAKE_TYPES, _Router

ROOT = Path(__file__).resolve().parents[1]
STATEMENT = (ROOT / "docs/tooling/COMPATIBILITY.md").read_text(encoding="utf-8")
DELEGATION = (ROOT / "docs/development/plans/beta-owner-delegation-20261224.md").read_text(encoding="utf-8")
REPORT_SCHEMA = json.loads((ROOT / "schemas/0.1.0-alpha/analysis-report.schema.json").read_text(encoding="utf-8"))

# What the statement promises, written out a second time: taking an item from the page and from the code together
# must fail here too. An item leaves these tables only after the notice period of the statement.
TOOLS = {
    "plugin-status": [], "workspaces": [],
    "analyze-work": ["kind", "request"], "analyze": ["request"], "prepare": ["request", "runDirectory"],
    "status": ["plan"], "verify": ["plan"], "execute": ["plan", "grantId"], "recover": ["plan", "grantId", "action"],
}
RUNTIME_TOOLS = {"status", "verify", "execute", "recover"}
ENVELOPE = {"schemaVersion", "operation", "status", "summary", "result", "evidenceRefs", "limits", "provenance"}
CAPABILITIES = {"schemaVersion", "envelopeSchemaVersion", "tools", "resources", "prompts", "deprecatedPrompts", "mode", "limits"}
STATUSES = {"ok", "refused", "unknown", "error"}
REPORT_FIELDS = {"reportVersion", "analysisId", "inputDigest", "sourceKind", "analyzer", "operations", "interactions",
                 "summary", "uncertainty", "limits", "executionAuthorization"}
PAIR_FIELDS = {"left", "right", "classification", "sharedResources", "reasons", "constraints", "evidence"}
CLASSES = {"independent-candidate", "ordered", "conflicting", "unknown"}
RESULT_VERSIONS = {"agent-braid-plugin/v0.2", "agent-braid-tooling/v0.1", "agent-braid-tooling/v0.2", "0.1.0-alpha"}
REGISTRIES = {"agent-braid-plugin-registry/v0.2", "agent-braid-plugin-registry/v0.1"}
_PLACE = {"--home", "--plugin-root"}
_CHANGE = _PLACE | {"--source-root", "--worktree-root", "--remove", "--apply", "--preview-digest", "--enable-runtime",
                    "--disable-runtime", "--grant-store"}
COMMANDS = {
    "plugin register": _PLACE | {"--repository", "--dry-run", "--yes"},
    "plugin setup": _CHANGE | {"--telemetry", "--prune-stale"},
    "plugin workspaces": _CHANGE,
    "plugin discover": _PLACE | {"--search-root", "--current", "--max-entries", "--max-depth"},
    "plugin doctor": _PLACE | {"--host", "--project"},
    "plugin delete-data": _PLACE | {"--dry-run", "--yes"},
    "plugin serve": _PLACE,
    "telemetry status": {"--format"}, "telemetry report": {"--format"}, "telemetry purge": {"--format"},
    "telemetry export": {"--format", "file"}, "telemetry merge": {"--format", "file"},
    "analyze": {"--format", "--telemetry", "input"},
    "analyze-git": {"--format", "--telemetry", "--provenance-output", "--allow-moved-base", "--textual-merge", "input"},
}


def section(heading: str) -> str:
    """The text below one heading of the statement, up to the next heading."""
    return re.split(r"^#+ ", STATEMENT.split(f"\n{heading}\n", 1)[1], maxsplit=1, flags=re.M)[0]


def table(heading: str) -> list[list[list[str]]]:
    """The rows of the table in a section; each cell is the list of its texts in code quotes."""
    rows = [line.strip("|").split("|") for line in section(heading).splitlines() if line.startswith("|")][2:]
    return [[re.findall(r"`([^`]+)`", cell) for cell in row] for row in rows]


def served(runtime: bool) -> dict:
    """The tool definitions of the plugin, without the SDK."""
    with tempfile.TemporaryDirectory() as name:
        base = Path(name).resolve()
        for part in ("source", "results", "grants"):
            (base / part).mkdir()
        config = core.ToolingConfig(base / "source", base / "results", grant_store=base / "grants" if runtime else None,
                                    runtime_enabled=runtime)
        service = plugin_mcp.WorkspaceService("ws", config)
        return {tool.name: tool for tool in plugin_mcp.tool_listing(_Router({"ws": service}), FAKE_TYPES)}


def missing_tools(tools: dict, expected: dict) -> list[str]:
    """What a caller of the listed tools would no longer find, or would have to add."""
    found = [f"tool {name}" for name in expected if name not in tools]
    for name in set(expected) & set(tools):
        required = expected[name] + ([] if name in plugin_mcp.BOOTSTRAP_TOOLS else ["workspaceId"])
        if sorted(tools[name].input_schema.get("required", [])) != sorted(required):
            found.append(f"arguments of {name}")
    return found


class _Stop(Exception):
    pass


def commands() -> dict[str, dict]:
    """Every command of the CLI and its options, read from the parser that `main` makes."""
    made = []

    def stop(parser, *_args, **_kwargs):
        made.append(parser)
        raise _Stop

    with mock.patch.object(argparse.ArgumentParser, "parse_args", stop):
        try:
            cli.main([])
        except _Stop:
            pass
    found = {}

    def walk(parser, path):
        groups = [action for action in parser._actions if isinstance(action, argparse._SubParsersAction)]
        if not groups or path and path[0] not in {"plugin", "telemetry"}:
            found[" ".join(path)] = {name: action for action in parser._actions
                                     for name in (action.option_strings or [action.dest])}
            return
        for name, child in groups[0].choices.items():
            walk(child, [*path, name])

    walk(made[0], [])
    return found


def missing_options(present: dict[str, dict]) -> list[str]:
    """Listed commands and options that are gone, and options that a listed command now requires and the page does not have."""
    found = [f"command {name}" for name in COMMANDS if name not in present]
    for name in set(COMMANDS) & set(present):
        found += [f"{name} {option}" for option in COMMANDS[name] - set(present[name])]
        found += [f"{name} requires {option}" for option, action in present[name].items()
                  if action.required and option not in COMMANDS[name]]
    return found


class StatementTests(unittest.TestCase):
    def test_it_is_a_draft_until_the_owner_approves_it(self):
        self.assertIn("promises nothing until the owner approves this text", STATEMENT)

    def test_decision_5_is_quoted_word_for_word(self):
        quote = [line for line in STATEMENT.splitlines() if line.startswith("> ")]
        self.assertEqual(len(quote), 2)
        self.assertIn("\n".join(quote), DELEGATION)

    def test_the_named_test_files_exist(self):
        for name in re.findall(r"`(tests/\w+\.py)`", section("## Tests")):
            self.assertTrue((ROOT / name).is_file(), name)


class MigrationTests(unittest.TestCase):
    def test_the_note_names_every_module_that_the_package_leaves_out(self):
        row = next(line for line in section("## Migration notes").splitlines() if "no longer have" in line and "Python modules" in line)
        self.assertEqual(set(re.findall(r"`(\w+)`", row.split("|")[2])), build_native_plugin.laboratory_modules())


class ToolTests(unittest.TestCase):
    def test_the_page_lists_the_tools_and_their_arguments(self):
        self.assertEqual({row[0][0]: row[1] for row in table("### MCP tools")}, TOOLS)

    def test_the_listed_tools_are_served_with_these_arguments(self):
        self.assertEqual(missing_tools(served(True), TOOLS), [])
        self.assertEqual(missing_tools(served(False), {name: TOOLS[name] for name in set(TOOLS) - RUNTIME_TOOLS}), [])

    def test_a_tool_or_an_argument_taken_away_is_found(self):
        for name in TOOLS:
            tools = served(True)
            del tools[name]
            self.assertEqual(missing_tools(tools, TOOLS), [f"tool {name}"])
        tools = served(True)
        tools["analyze-work"].input_schema["required"].remove("kind")
        self.assertEqual(missing_tools(tools, TOOLS), ["arguments of analyze-work"])


class ResultTests(unittest.TestCase):
    def test_the_page_lists_the_versions_the_code_writes(self):
        rows = table("### Results")
        self.assertEqual({row[0][0] for row in rows}, RESULT_VERSIONS)
        self.assertEqual({plugin_mcp.SCHEMA, core.SCHEMA_VERSION, core.SURFACE_VERSION, analysis.REPORT_VERSION}, RESULT_VERSIONS)
        self.assertEqual(set(rows[0][2]), ENVELOPE | {"workspaceId"} | STATUSES | {"status"})
        self.assertEqual(set(rows[2][2]), CAPABILITIES)
        self.assertEqual(set(rows[3][2]), CLASSES)

    def test_the_capabilities_have_the_listed_fields(self):
        with tempfile.TemporaryDirectory() as name:
            base = Path(name).resolve()
            (base / "source").mkdir(), (base / "results").mkdir()
            service = core.ToolingService(core.ToolingConfig(base / "source", base / "results"))
            self.assertLessEqual(CAPABILITIES, set(service.capabilities()))

    def test_the_envelope_declares_the_fields_and_the_statuses(self):
        schema = served(False)["analyze-work"].output_schema
        self.assertEqual(set(schema["required"]), ENVELOPE)
        self.assertEqual(set(schema["properties"]), ENVELOPE | {"workspaceId"})
        self.assertEqual(set(schema["properties"]["status"]["enum"]), STATUSES)

    def test_the_report_has_the_fields_and_a_report_without_one_is_refused(self):
        pair = REPORT_SCHEMA["properties"]["interactions"]["items"]
        self.assertLessEqual(REPORT_FIELDS, set(REPORT_SCHEMA["required"]))
        self.assertLessEqual(PAIR_FIELDS, set(pair["required"]))
        self.assertEqual(set(pair["properties"]["classification"]["enum"]), CLASSES)
        report = analysis.analyze(json.loads((ROOT / "examples/analysis/file-edits.json").read_text(encoding="utf-8")))
        validator = jsonschema.Draft202012Validator(REPORT_SCHEMA)
        self.assertTrue(validator.is_valid(report))
        for owner, fields in ((lambda value: value, REPORT_FIELDS), (lambda value: value["interactions"][0], PAIR_FIELDS)):
            for field in fields:
                broken = copy.deepcopy(report)
                del owner(broken)[field]
                self.assertFalse(validator.is_valid(broken), field)


class RequestTests(unittest.TestCase):
    """One request of each listed form through `analyze-work`; the recorded ones are in the SPEC-069 tests."""

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        base = Path(temp.name).resolve()
        self.repo = base / "repo"
        self.repo.mkdir(), (base / "results").mkdir()
        self.service = core.ToolingService(core.ToolingConfig(self.repo, base / "results"))

    def git(self, *args) -> str:
        # GIT_DIR of a Git hook would send these commits to the repository of the user, also with `-C`.
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        return subprocess.run(["git", "-C", str(self.repo), "-c", "user.name=t", "-c", "user.email=t@example.invalid",
                               "-c", "commit.gpgSign=false", *args], check=True, capture_output=True, text=True, env=env).stdout.strip()

    def requests(self) -> list[tuple[str, dict]]:
        self.git("init", "-q")
        self.git("commit", "-q", "--allow-empty", "-m", "base")
        base, operations = self.git("rev-parse", "HEAD"), []
        for name in ("a", "b"):
            self.git("checkout", "-q", "-b", name, base)
            (self.repo / f"{name}.txt").write_text(name)
            self.git("add", "."), self.git("commit", "-q", "-m", name)
            operations.append({"instanceId": name, "attemptId": f"{name}-1", "source": {"kind": "commit", "revision": name},
                               "dependencies": [], "uncertainPaths": []})
        envelope = json.loads((ROOT / "examples/analysis/file-edits.json").read_text(encoding="utf-8"))
        shared = [{"id": name, "effects": [{"kind": "write", "resource": "a.txt"}]} for name in ("a", "b")]
        return [("aim", envelope), ("aim", envelope["operations"]), ("aim", envelope["operations"][0]),
                ("git", {"gitAnalysisRequestVersion": "0.1.0-alpha", "repository": str(self.repo), "baseRevision": base,
                         "operations": operations}),
                ("units", {"unitsRequestVersion": "0.1.0-alpha", "units": shared})]

    def refused(self) -> list[str]:
        found = []
        for kind, request in self.requests():
            answer = self.service.invoke("analyze-work", {"kind": kind, "request": request}, threading.Event())
            if answer["status"] != "ok":
                found.append(kind)
        return found

    def test_the_page_lists_the_kinds_and_their_versions(self):
        rows = {row[0][0]: row[1] for row in table("### Requests of `analyze-work`")}
        self.assertEqual(rows, {"aim": ["analysisInputVersion", "0.1.0-alpha", "aimVersion", "0.2.0-draft"],
                                "git": ["gitAnalysisRequestVersion", "0.1.0-alpha"],
                                "units": ["unitsRequestVersion", "0.1.0-alpha"]})
        self.assertEqual(set(rows), set(analyze_work_schema.KINDS))

    def test_each_listed_form_is_answered(self):
        self.assertEqual(self.refused(), [])

    def test_a_version_that_is_no_longer_read_is_found(self):
        with mock.patch.object(core.units, "UNITS_REQUEST_VERSION", "0.2.0-alpha"):
            self.assertEqual(self.refused(), ["units"])


class RegistryTests(unittest.TestCase):
    """Reading and migrating both formats is tested in tests/test_plugin_registry.py."""

    def read(self, schema: str) -> dict:
        value = {"schema": schema, "workspaces": []}
        if schema != "agent-braid-plugin-registry/v0.1":
            value["telemetry"] = "off"
        return plugin_registry._inspect(json.dumps(value).encode(), Path("/nowhere"), migrate=True)["value"]

    def test_the_page_lists_the_two_formats_and_both_are_read_as_the_new_one(self):
        self.assertEqual({row[0][0] for row in table("### Registry")}, REGISTRIES)
        for schema in REGISTRIES:
            self.assertEqual(self.read(schema)["schema"], "agent-braid-plugin-registry/v0.2")

    def test_a_format_that_is_no_longer_read_is_found(self):
        with mock.patch.object(plugin_registry, "LEGACY_SCHEMA", "agent-braid-plugin-registry/v0.0"), \
                self.assertRaises(plugin_registry.RegistryError):
            self.read("agent-braid-plugin-registry/v0.1")


class CommandTests(unittest.TestCase):
    def test_the_page_lists_the_commands_and_their_options(self):
        self.assertEqual({row[0][0]: set(row[1]) for row in table("### Commands")}, COMMANDS)

    def test_the_listed_commands_and_options_exist(self):
        self.assertEqual(missing_options(commands()), [])

    def test_every_other_command_is_named_as_experimental(self):
        named = section("### Commands").split("**Experimental and not covered:**")[1]
        self.assertEqual(set(re.findall(r"`([^`]+)`", named)), set(commands()) - set(COMMANDS))

    def assert_refused(self, command: list[str]):
        with self.subTest(command[:2]), contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            self.assertNotEqual(cli.main(command), 0)

    def test_a_refused_command_does_not_have_status_0(self):
        """The commands whose refusal no other test runs through `main`.

        `telemetry purge` is a real one. The store is a file here, and HOME is a temporary directory too, so that the purge
        does not reach the store of the user when the code looks for it in another way."""
        with tempfile.TemporaryDirectory() as name:
            base = Path(name).resolve()
            store = base / "store"
            store.write_text("not a directory")
            place = ["--home", str(base / "home")]
            with mock.patch.object(tooling_telemetry, "default_directory", return_value=store), \
                    mock.patch.dict(os.environ, HOME=str(base / "user")):
                os.environ.pop("AGENT_BRAID_HOME", None), os.environ.pop("XDG_DATA_HOME", None)
                for command in (["telemetry", "status"], ["telemetry", "report"], ["telemetry", "purge"],
                                ["telemetry", "export", str(base / "batch")], ["telemetry", "merge", str(base / "absent")],
                                ["plugin", "workspaces", *place, "--apply"], ["plugin", "discover", *place, "--max-entries", "0"]):
                    self.assert_refused(command)
                # Without the extra `tooling`. The submodule too: once it is imported, blocking `mcp` alone lets the server start.
                with mock.patch.dict(sys.modules, {"mcp": None, "mcp.server.stdio": None}):
                    self.assert_refused(["plugin", "serve", *place])

    def test_a_command_or_an_option_taken_away_is_found(self):
        for name, options in COMMANDS.items():
            present = commands()
            del present[name]
            self.assertEqual(missing_options(present), [f"command {name}"])
            for option in options:
                present = commands()
                del present[name][option]
                self.assertEqual(missing_options(present), [f"{name} {option}"])


if __name__ == "__main__":
    unittest.main()
