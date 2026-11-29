# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-091 T004: lever arms as laboratory builds (REQ-005, REQ-006, REQ-024, REQ-032, REQ-043).

SC-005 one arm per buildable lever, each with its own digest; SC-007 two arms differing in two levers outside a
preregistered factorial are refused; SC-025 the release check fails a build with `alwaysLoad` and no OD-10 record;
SC-033 the analyze-work definition stays within the D12 cap in every lever build; SC-045 the description overlay
reaches the build output only and the canonical SKILL.md hash is unchanged.

The boundary tests at the end move to `tests/test_spec091_boundaries.py` once SPEC-091 T003 has created it.
"""

from __future__ import annotations

import hashlib
import importlib.util
import itertools
import json
import shutil
import subprocess
import sys
import tempfile
import types as pytypes
import unittest
from pathlib import Path
from unittest import mock

from agent_braid import lightning_levers as levers
from agent_braid import plugin_mcp
from agent_braid import tooling_mcp as core
from agent_braid.plugin_package import inventory, verify_package
from scripts import spec069_tool_schemas as generator
from scripts import spec079_freeze as freeze
from scripts.build_native_plugin import package_skill

ROOT = Path(__file__).resolve().parents[1]
CANONICAL_SKILL = ROOT / "integrations/agent-braid/skills/agent-braid-analyze/SKILL.md"
TOOLING_MCP = ROOT / "agent_braid/tooling_mcp.py"
ADR_0038 = ROOT / "docs/adr/0038-analyze-work-request-contract.md"
COMMIT = "c8396d6a" + "0" * 32
HAS_MCP = importlib.util.find_spec("mcp") is not None


class Tool:
    """Stand-in for mcp.types.Tool exposing the attribute names the plugin listing writes into."""

    def __init__(self, **kwargs):
        self.__dict__.update(kwargs)
        self.input_schema = kwargs["inputSchema"]
        self.output_schema = kwargs.get("outputSchema")


FAKE_TYPES = pytypes.SimpleNamespace(Tool=Tool, ToolAnnotations=lambda **kw: kw)


class _Router:
    def __init__(self, services):
        self.services = services


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def arm(*flags, host="claude-code", model="claude-sonnet-5-5", commit=COMMIT):
    return levers.Arm(plugin_commit=commit, host=host, model=model, levers=frozenset(flags))


def make_build(parent: Path) -> Path:
    """A synthetic build output with the packaged analyze skill, provenance and a matching inventory."""
    plugin = parent / "plugins/agent-braid"
    skill = plugin / "skills/analyze/SKILL.md"
    skill.parent.mkdir(parents=True)
    skill.write_text(package_skill(CANONICAL_SKILL.read_text(encoding="utf-8")), encoding="utf-8")
    (plugin / "plugin.json").write_text(json.dumps({"name": "agent-braid", "version": "0.0.0-test"}))
    (plugin / "provenance.json").write_text(json.dumps({"schema": "agent-braid-plugin-provenance/v1",
                                                        "version": "0.0.0-test", "sourceCommit": COMMIT,
                                                        "sourceDirty": False}))
    (plugin / "package-inventory.json").write_text(json.dumps({"schema": "agent-braid-plugin-package/v1",
                                                               "version": "0.0.0-test", "files": inventory(plugin)}))
    return plugin


class _Temp(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.base = Path(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    def listing(self):
        """The plugin's tool listing for one registered workspace, through the shipped facade."""
        for name in ("s", "r"):
            (self.base / name).mkdir(exist_ok=True)
        service = plugin_mcp.WorkspaceService("ws", core.ToolingConfig(self.base / "s", self.base / "r"))
        return plugin_mcp.tool_listing(_Router({"ws": service}), FAKE_TYPES)


# --- REQ-005 / SC-005: the lever catalogue -------------------------------------------------------------------
class CatalogueTests(unittest.TestCase):
    def test_catalogue_names_the_five_req005_levers_and_builds_the_three_of_t004(self):
        self.assertEqual(levers.LEVERS, ("alwaysLoad", "serverInstructions", "descriptionOverlay", "hook",
                                         "explicitCommand"))
        self.assertEqual(levers.BUILDABLE, ("alwaysLoad", "serverInstructions", "descriptionOverlay"))

    def test_one_arm_per_buildable_lever_each_with_its_own_digest(self):
        arms = [arm()] + [arm(flag) for flag in levers.BUILDABLE]
        digests = [item.digest for item in arms]
        self.assertEqual(len(set(digests)), len(arms))
        for value in digests:
            self.assertRegex(value, r"^sha256:[0-9a-f]{64}$")

    def test_the_digest_is_stable_and_covers_every_field_and_lever_text(self):
        self.assertEqual(arm("descriptionOverlay").digest, arm("descriptionOverlay").digest)
        base = arm("descriptionOverlay").digest
        self.assertNotEqual(arm("descriptionOverlay", host="codex").digest, base)
        self.assertNotEqual(arm("descriptionOverlay", model="other").digest, base)
        self.assertNotEqual(arm("descriptionOverlay", commit="1" * 40).digest, base)
        # Mutation control: editing a lever text changes the digest of every arm that enables it.
        with mock.patch.object(levers, "USE_CASE_FIRST_DESCRIPTION", levers.USE_CASE_FIRST_DESCRIPTION + " x"):
            self.assertNotEqual(arm("descriptionOverlay").digest, base)
            self.assertEqual(arm("alwaysLoad").digest, arm("alwaysLoad").digest)
        with mock.patch.object(levers, "LAB_INSTRUCTIONS_SENTENCE", "changed"):
            self.assertEqual(arm("descriptionOverlay").digest, base)  # a text the arm does not enable

    def test_od27_pilot_arms_are_the_shipped_build_and_the_description_overlay(self):
        shipped, overlay = levers.pilot_arms(COMMIT, "claude-code", "claude-sonnet-5-5")
        self.assertEqual(shipped.levers, frozenset())
        self.assertEqual(overlay.levers, frozenset({"descriptionOverlay"}))
        levers.check_comparison(shipped, overlay)

    def test_arms_refuse_unknown_levers_and_malformed_identity(self):
        for bad in ({"plugin_commit": "abc"}, {"host": ""}, {"model": ""}, {"levers": frozenset({"paths"})},
                    {"levers": {"alwaysLoad"}}):
            fields = {"plugin_commit": COMMIT, "host": "claude-code", "model": "m", "levers": frozenset(), **bad}
            with self.subTest(bad=bad), self.assertRaises(levers.LeverError):
                levers.Arm(**fields)

    def test_host_caps_are_recorded_with_their_source_and_every_lever_text_fits(self):
        caps = levers.HOST_CAPS["claude-code"]
        self.assertEqual(caps["skillDescriptionChars"], 1536)
        self.assertEqual(caps["serverInstructionsChars"], 4096)
        self.assertEqual(caps["upfrontToolDescriptionChars"], 4096)
        self.assertEqual(caps["verified"], "2026-11-29")
        self.assertTrue(all(url.startswith("https://code.claude.com/docs/") for url in caps["sources"]))
        self.assertEqual(levers.cap_problems(), [])

    def test_negative_control_a_lever_text_over_its_cap_is_reported(self):
        with mock.patch.object(levers, "USE_CASE_FIRST_DESCRIPTION", "x" * 1537):
            self.assertTrue(any("skill description" in item for item in levers.cap_problems()))
        with mock.patch.object(levers, "LAB_INSTRUCTIONS_SENTENCE", "x" * 4096):
            self.assertTrue(any("server instructions" in item for item in levers.cap_problems()))

    def test_the_overlay_leads_with_the_use_case_and_is_a_plain_yaml_scalar(self):
        text = levers.USE_CASE_FIRST_DESCRIPTION
        self.assertTrue(text.startswith("Use when asked whether"))
        self.assertNotIn(": ", text)
        self.assertNotIn("\n", text)
        self.assertNotIn("#", text)
        self.assertNotIn(text, CANONICAL_SKILL.read_text(encoding="utf-8"))


# --- REQ-006 / SC-007: one difference per arm --------------------------------------------------------------
class ComparisonTests(unittest.TestCase):
    def test_two_levers_outside_a_factorial_are_refused(self):
        with self.assertRaisesRegex(levers.LeverError, "more than one lever"):
            levers.check_comparison(arm(), arm("alwaysLoad", "serverInstructions"))
        with self.assertRaisesRegex(levers.LeverError, "more than one lever"):
            levers.check_comparison(arm("alwaysLoad"), arm("serverInstructions"))

    def test_one_lever_and_an_aa_pair_are_accepted(self):
        levers.check_comparison(arm(), arm("alwaysLoad"))
        levers.check_comparison(arm("serverInstructions"), arm("serverInstructions"))

    def test_arms_must_share_plugin_commit_host_and_model(self):
        for other in (arm("alwaysLoad", commit="1" * 40), arm("alwaysLoad", host="codex"),
                      arm("alwaysLoad", model="other")):
            with self.subTest(other=other), self.assertRaisesRegex(levers.LeverError, "share"):
                levers.check_comparison(arm(), other)

    def test_a_preregistered_factorial_allows_differences_within_its_levers_only(self):
        levers.check_comparison(arm(), arm("descriptionOverlay", "hook"), factorial="description-x-hook")
        levers.check_comparison(arm("alwaysLoad"), arm("alwaysLoad", "descriptionOverlay", "hook"),
                                factorial="description-x-hook")
        with self.assertRaisesRegex(levers.LeverError, "outside"):
            levers.check_comparison(arm(), arm("descriptionOverlay", "alwaysLoad"), factorial="description-x-hook")
        with self.assertRaisesRegex(levers.LeverError, "preregistered"):
            levers.check_comparison(arm(), arm("alwaysLoad", "serverInstructions"), factorial="any")


# --- REQ-043 / SC-045 and the build: overlays reach the build output only ---------------------------------------
class BuildTests(_Temp):
    def test_the_shipped_arm_leaves_the_build_byte_identical(self):
        plugin = make_build(self.base / "a")
        before = inventory(plugin)
        package = (plugin / "package-inventory.json").read_bytes()
        record = levers.build_arm(plugin, arm())
        self.assertEqual(inventory(plugin), before)
        self.assertEqual((plugin / "package-inventory.json").read_bytes(), package)
        self.assertFalse((plugin / plugin_mcp.LAB_LEVERS_NAME).exists())
        self.assertEqual(record["levers"], [])
        self.assertEqual(record["armDigest"], arm().digest)

    def test_the_overlay_changes_only_the_description_line_of_the_built_skill(self):
        canonical_before = sha256_file(CANONICAL_SKILL)
        plugin = make_build(self.base / "a")
        skill = plugin / "skills/analyze/SKILL.md"
        packaged = skill.read_text(encoding="utf-8")
        record = levers.build_arm(plugin, arm("descriptionOverlay"))
        built = skill.read_text(encoding="utf-8")
        self.assertIn("description: " + levers.USE_CASE_FIRST_DESCRIPTION + "\n", built)
        before_lines, after_lines = packaged.splitlines(), built.splitlines()
        self.assertEqual(len(before_lines), len(after_lines))
        changed = [i for i, (x, y) in enumerate(zip(before_lines, after_lines)) if x != y]
        self.assertEqual(len(changed), 1)
        self.assertTrue(before_lines[changed[0]].startswith("description: "))
        # SC-045: the canonical skill is unchanged and only the build output carries the overlay.
        self.assertEqual(sha256_file(CANONICAL_SKILL), canonical_before)
        self.assertNotIn(levers.USE_CASE_FIRST_DESCRIPTION, CANONICAL_SKILL.read_text(encoding="utf-8"))
        self.assertEqual(record["overlay"]["path"], "skills/analyze/SKILL.md")
        self.assertEqual(record["overlay"]["overlaySha256"], sha256_file(skill))
        verify_package(plugin)  # the lab build stays self-consistent

    def test_lever_builds_are_digest_stable_and_distinct(self):
        digests = {}
        for flags in [()] + [(flag,) for flag in levers.BUILDABLE] + [tuple(levers.BUILDABLE)]:
            first = levers.build_arm(make_build(self.base / f"{'-'.join(flags) or 'shipped'}-1"), arm(*flags))
            second = levers.build_arm(make_build(self.base / f"{'-'.join(flags) or 'shipped'}-2"), arm(*flags))
            self.assertEqual(first["buildDigest"], second["buildDigest"])
            self.assertEqual(first, second)
            digests[flags] = first["buildDigest"]
        self.assertEqual(len(set(digests.values())), len(digests))

    def test_the_lab_manifest_and_provenance_mark_a_laboratory_build(self):
        plugin = make_build(self.base / "a")
        record = levers.build_arm(plugin, arm("alwaysLoad", "serverInstructions"))
        manifest = json.loads((plugin / plugin_mcp.LAB_LEVERS_NAME).read_text())
        self.assertEqual(manifest["schema"], levers.LAB_SCHEMA)
        self.assertIs(manifest["laboratory"], True)
        self.assertEqual(manifest["levers"], ["alwaysLoad", "serverInstructions"])
        self.assertEqual(manifest["armDigest"], record["armDigest"])
        provenance = json.loads((plugin / "provenance.json").read_text())
        self.assertEqual(provenance["laboratory"]["armDigest"], record["armDigest"])
        self.assertIs(provenance["laboratory"]["releasable"], False)

    def test_the_overlay_hashes_are_recorded_in_the_build_and_checked_when_served(self):
        plugin = make_build(self.base / "a")
        record = levers.build_arm(plugin, arm("descriptionOverlay"))
        provenance = json.loads((plugin / "provenance.json").read_text())
        manifest = json.loads((plugin / plugin_mcp.LAB_LEVERS_NAME).read_text())
        self.assertEqual(provenance["laboratory"]["overlay"], record["overlay"])
        self.assertEqual(manifest["overlay"], record["overlay"])
        plugin_mcp._lab_levers(plugin)
        skill = plugin / "skills/analyze/SKILL.md"
        skill.write_text(skill.read_text() + "x")
        with self.assertRaisesRegex(levers.LeverError, "overlay"):
            plugin_mcp._lab_levers(plugin)

    def test_build_refuses_an_arm_whose_commit_is_not_the_clean_build_commit(self):
        plugin = make_build(self.base / "a")
        with self.assertRaisesRegex(levers.LeverError, "clean build"):
            levers.build_arm(plugin, arm("alwaysLoad", commit="f" * 40))
        provenance = json.loads((plugin / "provenance.json").read_text())
        (plugin / "provenance.json").write_text(json.dumps(dict(provenance, sourceDirty=True)))
        (plugin / "package-inventory.json").write_text(json.dumps({"schema": "agent-braid-plugin-package/v1",
                                                                   "version": "0.0.0-test", "files": inventory(plugin)}))
        with self.assertRaisesRegex(levers.LeverError, "clean build"):
            levers.build_arm(plugin, arm("alwaysLoad"))
        self.assertFalse((plugin / plugin_mcp.LAB_LEVERS_NAME).exists())

    def test_a_build_interrupted_after_marking_stays_unreleasable_and_keeps_the_shipped_skill(self):
        plugin = make_build(self.base / "a")
        skill = (plugin / "skills/analyze/SKILL.md").read_bytes()
        real = levers._write_json
        calls = []

        def failing(path, value):
            calls.append(path.name)
            if len(calls) == 2:
                raise OSError("disk full")
            real(path, value)

        with mock.patch.object(levers, "_write_json", failing), self.assertRaises(OSError):
            levers.build_arm(plugin, arm("descriptionOverlay"))
        self.assertEqual(calls[0], "provenance.json")
        self.assertEqual((plugin / "skills/analyze/SKILL.md").read_bytes(), skill)
        problems = levers.release_problems(plugin)
        self.assertTrue(any("laboratory" in item for item in problems))
        self.assertTrue(any("package-inventory.json" in item for item in problems))

    def test_build_refuses_the_repository_a_tampered_build_and_a_second_application(self):
        with self.assertRaisesRegex(levers.LeverError, "outside the repository"):
            levers.build_arm(ROOT / "integrations/agent-braid", arm("descriptionOverlay"))
        plugin = make_build(self.base / "a")
        (plugin / "plugin.json").write_text("{}")
        with self.assertRaisesRegex(levers.LeverError, "intact"):
            levers.build_arm(plugin, arm("descriptionOverlay"))
        plugin = make_build(self.base / "b")
        levers.build_arm(plugin, arm("alwaysLoad"))
        with self.assertRaisesRegex(levers.LeverError, "already"):
            levers.build_arm(plugin, arm("alwaysLoad"))

    def test_build_refuses_unbuildable_levers_other_hosts_and_a_missing_description(self):
        plugin = make_build(self.base / "a")
        for bad in (arm("hook"), arm("explicitCommand"), arm("alwaysLoad", host="codex")):
            with self.subTest(bad=bad), self.assertRaises(levers.LeverError):
                levers.build_arm(plugin, bad)
        self.assertFalse((plugin / plugin_mcp.LAB_LEVERS_NAME).exists())
        skill = plugin / "skills/analyze/SKILL.md"
        skill.write_text(skill.read_text().replace("description: ", "summary: ", 1))
        (plugin / "package-inventory.json").write_text(json.dumps({"schema": "agent-braid-plugin-package/v1",
                                                                   "version": "0.0.0-test", "files": inventory(plugin)}))
        with self.assertRaisesRegex(levers.LeverError, "description"):
            levers.build_arm(plugin, arm("descriptionOverlay"))


# --- the plugin facade: lab flags only, default byte-unchanged -----------------------------------------------
class ServerWrapTests(_Temp):
    def test_without_a_lab_manifest_the_facade_has_no_levers_and_never_loads_the_module(self):
        plugin = make_build(self.base / "a")
        self.assertIsNone(plugin_mcp._lab_levers(None))
        self.assertIsNone(plugin_mcp._lab_levers(plugin))
        probe = ("import sys; from pathlib import Path; from agent_braid import plugin_mcp; "
                 f"assert plugin_mcp._lab_levers(Path({str(plugin)!r})) is None; "
                 "assert 'agent_braid.lightning_levers' not in sys.modules")
        subprocess.run([sys.executable, "-c", probe], cwd=ROOT, check=True)

    def test_shipped_instructions_keep_their_bytes(self):
        self.assertEqual(hashlib.sha256(plugin_mcp.INSTRUCTIONS.encode()).hexdigest(),
                         levers.SHIPPED_INSTRUCTIONS_SHA256)
        source = (ROOT / "agent_braid/plugin_mcp.py").read_text(encoding="utf-8")
        self.assertIn("instructions=INSTRUCTIONS if lab is None else lab.instructions(INSTRUCTIONS)", source)

    def test_always_load_marks_analyze_work_only_and_keeps_every_model_facing_byte(self):
        plugin = make_build(self.base / "a")
        levers.build_arm(plugin, arm("alwaysLoad"))
        lab = plugin_mcp._lab_levers(plugin)
        shipped = self.listing()
        wrapped = lab.wrap_tools(self.listing())
        self.assertEqual([t.name for t in wrapped], [t.name for t in shipped])
        for before, after in zip(shipped, wrapped):
            self.assertEqual((after.description, after.input_schema), (before.description, before.input_schema))
            self.assertEqual(getattr(after, "meta", None),
                             {"anthropic/alwaysLoad": True} if after.name == "analyze-work" else None)
        self.assertEqual(lab.instructions(plugin_mcp.INSTRUCTIONS), plugin_mcp.INSTRUCTIONS)

    def test_server_instructions_lever_appends_the_lab_sentence_only(self):
        plugin = make_build(self.base / "a")
        levers.build_arm(plugin, arm("serverInstructions"))
        lab = plugin_mcp._lab_levers(plugin)
        self.assertEqual(lab.instructions(plugin_mcp.INSTRUCTIONS),
                         plugin_mcp.INSTRUCTIONS + " " + levers.LAB_INSTRUCTIONS_SENTENCE)
        self.assertTrue(all(getattr(t, "meta", None) is None for t in lab.wrap_tools(self.listing())))

    def test_a_tampered_lab_manifest_refuses_to_serve(self):
        mutations = {
            "schema": lambda m, p: m.update(schema="other"),
            "not laboratory": lambda m, p: m.update(laboratory=False),
            "unbuildable lever": lambda m, p: m.update(levers=["hook"]),
            "arm digest": lambda m, p: m.update(armDigest="sha256:" + "0" * 64),
            "provenance": lambda m, p: p.pop("laboratory"),
        }
        for name, mutate in mutations.items():
            with self.subTest(name=name):
                plugin = make_build(self.base / name.replace(" ", "-"))
                levers.build_arm(plugin, arm("alwaysLoad"))
                manifest = json.loads((plugin / plugin_mcp.LAB_LEVERS_NAME).read_text())
                provenance = json.loads((plugin / "provenance.json").read_text())
                mutate(manifest, provenance)
                (plugin / plugin_mcp.LAB_LEVERS_NAME).write_text(json.dumps(manifest))
                (plugin / "provenance.json").write_text(json.dumps(provenance))
                with self.assertRaises(levers.LeverError):
                    plugin_mcp._lab_levers(plugin)

    @unittest.skipUnless(HAS_MCP, "the optional mcp SDK is not installed")
    def test_real_sdk_serializes_always_load_as_tool_meta(self):
        import mcp.types as types
        plugin = make_build(self.base / "a")
        levers.build_arm(plugin, arm("alwaysLoad"))
        tool = types.Tool(name="analyze-work", inputSchema={"type": "object"})
        other = types.Tool(name="analyze", inputSchema={"type": "object"})
        wrapped = plugin_mcp._lab_levers(plugin).wrap_tools([tool, other])
        dumped = [item.model_dump(by_alias=True, exclude_none=True, mode="json") for item in wrapped]
        self.assertEqual(dumped[0]["_meta"], {"anthropic/alwaysLoad": True})
        self.assertNotIn("_meta", dumped[1])

    @unittest.skipUnless(HAS_MCP, "the optional mcp SDK is not installed")
    def test_real_sdk_serves_the_lab_levers_and_the_shipped_surface_otherwise(self):
        import asyncio
        from mcp import Client
        for name in ("s", "r"):
            (self.base / name).mkdir()
        service = plugin_mcp.WorkspaceService("ws", core.ToolingConfig(self.base / "s", self.base / "r"))
        lab = make_build(self.base / "lab")
        levers.build_arm(lab, arm("alwaysLoad", "serverInstructions"))
        shipped = make_build(self.base / "shipped")

        async def served(root):
            router = pytypes.SimpleNamespace(services={"ws": service}, plugin_root=root)
            async with Client(plugin_mcp.create_server(router), mode="auto") as client:
                tools = {tool.name: tool for tool in (await client.list_tools()).tools}
                return client.instructions, {name: tool.meta for name, tool in tools.items()}

        instructions, metas = asyncio.run(served(lab))
        self.assertEqual(instructions, plugin_mcp.INSTRUCTIONS + " " + levers.LAB_INSTRUCTIONS_SENTENCE)
        self.assertEqual(metas.pop("analyze-work"), {"anthropic/alwaysLoad": True})
        self.assertTrue(all(value is None for value in metas.values()))
        for root in (shipped, None):
            instructions, metas = asyncio.run(served(root))
            self.assertEqual(instructions, plugin_mcp.INSTRUCTIONS)
            self.assertTrue(all(value is None for value in metas.values()))


# --- REQ-032 / SC-033: the D12 cap in every lever build ----------------------------------------------------------
class CapTests(_Temp):
    def test_every_lever_build_keeps_analyze_work_within_the_d12_cap(self):
        for size in range(len(levers.BUILDABLE) + 1):
            for flags in itertools.combinations(levers.BUILDABLE, size):
                with self.subTest(flags=flags):
                    plugin = make_build(self.base / ("-".join(flags) or "shipped"))
                    levers.build_arm(plugin, arm(*flags))
                    lab = plugin_mcp._lab_levers(plugin)
                    tools = self.listing() if lab is None else lab.wrap_tools(self.listing())
                    self.assertEqual(levers.definition_problems(tools), [])
                    analyze_work = next(t for t in tools if t.name == "analyze-work")
                    definition = {"name": analyze_work.name, "description": analyze_work.description,
                                  "inputSchema": analyze_work.input_schema}
                    self.assertLessEqual(generator.approximate_tokens(definition), generator.TOKEN_CAP)

    def test_negative_control_a_padded_definition_breaks_the_cap(self):
        tools = self.listing()
        analyze_work = next(t for t in tools if t.name == "analyze-work")
        analyze_work.description += " pad" * 40
        self.assertTrue(any("D12" in item for item in levers.definition_problems(tools)))
        analyze_work.description = "x" * 4097
        self.assertTrue(any("4096" in item for item in levers.definition_problems(tools)))
        self.assertTrue(any("analyze-work" in item for item in levers.definition_problems(
            [t for t in tools if t.name != "analyze-work"])))


# --- REQ-024 / SC-025: the OD-10 release check -------------------------------------------------------------------
class ReleaseCheckTests(_Temp):
    def test_the_shipped_build_and_surface_pass(self):
        plugin = make_build(self.base / "a")
        self.assertEqual(levers.release_problems(plugin), [])
        self.assertEqual(levers.surface_problems(self.listing(), plugin_mcp.INSTRUCTIONS), [])

    def test_a_lab_build_with_always_load_and_no_od10_record_fails(self):
        plugin = make_build(self.base / "a")
        levers.build_arm(plugin, arm("alwaysLoad"))
        problems = levers.release_problems(plugin)
        self.assertTrue(any("REQ-024" in item and "OD-10" in item for item in problems))
        self.assertTrue(any("laboratory" in item for item in problems))

    def test_a_lab_description_overlay_is_never_releasable(self):
        plugin = make_build(self.base / "a")
        levers.build_arm(plugin, arm("descriptionOverlay"))
        problems = levers.release_problems(plugin)
        self.assertTrue(any("laboratory" in item for item in problems))
        self.assertFalse(any("REQ-024" in item for item in problems))

    def test_negative_control_removing_the_lab_manifest_still_fails_on_provenance(self):
        plugin = make_build(self.base / "a")
        levers.build_arm(plugin, arm("alwaysLoad"))
        (plugin / plugin_mcp.LAB_LEVERS_NAME).unlink()
        self.assertTrue(any("laboratory" in item for item in levers.release_problems(plugin)))

    def test_shipped_instruction_or_meta_changes_need_the_od10_record(self):
        changed = plugin_mcp.INSTRUCTIONS + " Use analyze-work."
        self.assertTrue(any("OD-10" in item for item in levers.surface_problems(self.listing(), changed)))
        tools = self.listing()
        next(t for t in tools if t.name == "analyze").meta = {"anthropic/alwaysLoad": True}
        self.assertTrue(any("OD-10" in item for item in levers.surface_problems(tools, plugin_mcp.INSTRUCTIONS)))
        accepted = self.base / "adr.md"
        accepted.write_text(ADR_0038.read_text(encoding="utf-8")
                            + "\n- **Amendment (accepted 2027-01-05, SPEC-091 OD-10):** `_meta` and instructions.\n")
        self.assertEqual(levers.surface_problems(tools, changed, adr=accepted), [])

    def test_a_proposed_or_unrelated_amendment_is_not_the_od10_record(self):
        self.assertFalse(levers.od10_recorded(ADR_0038.read_text(encoding="utf-8")))
        for line in ("- **Amendment (proposed 2027-01-05, SPEC-091 OD-10; not accepted):** x",
                     "- **Amendment (accepted 2027-01-05, SPEC-069 T005):** x",
                     "Amendment (accepted 2027-01-05, SPEC-091 OD-10) in prose"):
            with self.subTest(line=line):
                self.assertFalse(levers.od10_recorded(line + "\n"))
        self.assertTrue(levers.od10_recorded("- **Amendment (accepted 2027-01-05, SPEC-091 OD-10):** x\n"))


# --- boundaries (move to tests/test_spec091_boundaries.py after T003) --------------------------------------------
class BoundaryTests(_Temp):
    """REQ-023 / REQ-043: the SPEC-079 bound files stay byte-identical through every lever build."""

    def test_spec079_bound_files_match_the_v4_freeze(self):
        record = freeze.load(ROOT)
        for path in ("agent_braid/tooling_mcp.py", freeze.SKILL):
            self.assertEqual(record["files"][path], freeze.sha256(ROOT, path), path)

    def test_every_lever_build_leaves_the_repository_files_unchanged(self):
        watched = [CANONICAL_SKILL, TOOLING_MCP, ROOT / "agent_braid/plugin_mcp.py", ADR_0038]
        before = {path: sha256_file(path) for path in watched}
        for flags in [()] + [(flag,) for flag in levers.BUILDABLE]:
            levers.build_arm(make_build(self.base / ("-".join(flags) or "shipped")), arm(*flags))
        self.assertEqual({path: sha256_file(path) for path in watched}, before)

    def test_the_lever_module_writes_nothing_under_the_repository(self):
        source = (ROOT / "agent_braid/lightning_levers.py").read_text(encoding="utf-8")
        self.assertNotIn("integrations/agent-braid/skills", source)
        self.assertNotIn("tooling_mcp", source)


if __name__ == "__main__":
    unittest.main()
