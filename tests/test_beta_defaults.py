# SPDX-License-Identifier: AGPL-3.0-only
"""AXM-12: the test that asserts the default of each unproven feature, and no authority set to true in product code.

The features are F01 to F16 of docs/development/plans/alpha-exit-matrix-20261222.md and F17 to F19 of its addendum.
The first test of a feature asserts its default; the others are for the further clauses of its row. This module does
not run them: docs/development/plans/beta-defaults-20261229.md has the command.
"""
from __future__ import annotations

import ast
import importlib
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULTS = {
    "F01": ("test_harness_cli.CapabilitiesTests.test_capabilities_are_experimental_effect_free_and_name_the_t007_no_go",
            "test_native_plugin_build.OpenCodeBuildTests.test_seven_skills_by_default_and_the_harness_skill_only_on_request"),
    "F02": ("test_harness_auto_promotion.StateMachineTests.test_a_run_is_disabled_by_default_and_never_active",
            "test_harness_promotion.DecisionTests.test_automatic_promotion_is_disabled",
            "test_harness_lifecycle.DefaultAndInstallTests.test_default_is_not_installed_and_reading_status_writes_nothing"),
    "F03": ("test_harness_cli.PointerViewTests.test_fresh_pointers_aligned_and_nothing_written",),
    "F04": ("test_harness_otel_store.ConsentTests.test_only_the_derivation_command_writes_spans",
            "test_harness_otel_export.ExportTests.test_delivery_only_by_the_export_command_and_never_resent"),
    "F05": ("test_system_one_shadow.ConfigTests.test_system_one_mode_is_closed",
            "test_system_one_shadow_boundaries.ShadowBoundaryTests.test_off_never_imports_the_shadow_module"),
    "F06": ("test_system_one_promotion.PluginWiringTests.test_off_and_shadow_status_report_configured_reason",
            "test_system_one_promotion.PluginWiringTests.test_advise_without_go_serves_shadow_and_reports_the_reason"),
    "F07": ("test_system_one_cli.SystemOneCliTests.test_an_analysis_makes_no_decision",),
    "F08": ("test_lightning_cli.WizardTests.test_status_reports_consent_and_runs",
            "test_lightning_runner.CliTests.test_dry_run_fake_run_status_report_and_consent"),
    "F09": ("test_spec075_cli.DisabledTests.test_export_is_disabled_by_default",),
    "F10": ("test_plugin_registry.PluginRegistryTests.test_new_registry_uses_v02_with_default_off_telemetry",
            "test_tooling_telemetry.TelemetryIntegrationTests.test_cli_equivalence_success_refusal_and_management",
            "test_harness_cli_telemetry.HarnessCliTelemetryTests.test_consent_off_by_default_and_explicit_off_leave_no_store"),
    "F11": ("test_view_cli.ServeTests.test_usage_telemetry_is_off_unless_the_option_is_given",),
    "F12": ("test_view_cli.BoundaryTests.test_an_analysis_and_the_plugin_router_start_no_viewer",
            "test_view_cli.DiscoveryServeTests.test_serving_leaves_the_registry_and_its_home_untouched",
            "test_view_boundaries.ExecutionAuthorizationTests."
            "test_no_viewer_module_sets_execution_authorization_to_anything_but_false"),
    "F13": ("test_tooling_mcp.ToolingServiceTests.test_runtime_mutations_are_not_advertised_or_dispatchable_by_default",
            "test_m4_alpha_policy.RuntimePolicyTests.test_a_plan_is_serial_unless_parallel_is_named",
            "test_m4_alpha_policy.RuntimePolicyTests.test_missing_grant_cannot_execute"),
    "F14": ("test_forecast_policy.ForecastPolicyTests.test_no_mode_is_assumed_and_off_keeps_the_reference",),
    "F15": ("test_tooling_mcp.ToolingServiceTests.test_both_server_commands_start_with_every_option_off",),
    "F16": ("test_plugin_package.WorkflowPackagingTests.test_default_build_excludes_workflows_and_verifies",),
    "F17": ("test_notify_package.BuildTests.test_a_build_carries_the_companion_only_on_request",
            "test_notify_package.BuildTests.test_the_main_plugin_does_not_depend_on_the_companion",
            "test_plugin_package.WorkflowPackagingTests.test_claude_manifest_declares_no_workflows_override_and_no_other_components",
            "test_notify_package.InstallTests.test_only_the_option_installs_the_companion",
            "test_notify_package.InstallTests.test_a_rerun_updates_both_and_only_with_the_option",
            "test_plugin_notices.SettingsTests.test_the_mode_its_source_and_the_switches",
            "test_notify_companion.SettingTests.test_a_mode_that_is_not_audit_or_warn_starts_no_process",
            "test_notify_companion.TreeTests.test_no_source_names_a_decision"),
    "F18": ("test_plugin_hook_check.WorkspaceTests.test_only_a_registered_root_that_holds_the_cwd_is_read",
            "test_plugin_hook_check.WorkspaceTests.test_a_run_changes_nothing_but_the_record"),
    "F19": ("test_view_cli.ServeTests.test_the_inbox_is_wired_to_both_hook_routes_and_keeps_text_only_with_the_option",
            "test_view_inbox.RouteTests.test_no_route_answers_or_decides",
            "test_view_inbox.SentinelOffTests.test_the_sentinel_is_only_in_the_pending_answer_and_only_with_the_switch",
            "test_notify_companion.TreeTests.test_the_registrations_are_the_table_and_nothing_else"),
}
AUTHORITY = {"executionauthorization", "automaticpromotion"}  # as a field and as a Python constant or attribute
PRODUCT = ("agent_braid", "integrations", "schemas", "scripts", "examples", "research", "install.sh")
IN_TEXT = re.compile(r"""(?:execution[_-]?authorization|automatic[_-]?promotion)["'\]\\]*\s*[:=]\s*[\\"']*(?:true|1|!0)\b"""
                     r"""|(?:execution[_-]?authorization|automatic[_-]?promotion)[\\"']*\s*[:=]\s*\{[^{}]*?\b(?:const|default|enum)[\\"']*\s*:"""
                     r"""\s*(?:\[[^\]]*?)?\btrue\b""", re.IGNORECASE)


def _is_authority(name):
    """Also as a dotted attribute (agent_braid.execution_authorization) and as an option (--execution-authorization)."""
    return isinstance(name, str) and re.sub("[_-]", "", name.rpartition(".")[2]).lower() in AUTHORITY


def _name(node):
    if isinstance(node, ast.Starred):
        node = node.value
    if isinstance(node, ast.Subscript):
        node = node.slice
    return getattr(node, "value", None) if isinstance(node, ast.Constant) else getattr(node, "id", getattr(node, "attr", None))


def _targets(target, value):
    """The names that an assignment gives a value, each with its own value where both sides are written out."""
    if not isinstance(target, (ast.Tuple, ast.List)):
        return [(_name(target), value)]
    parts = [value] * len(target.elts)
    if isinstance(value, (ast.Tuple, ast.List)) and len(value.elts) == len(parts) \
            and not any(isinstance(item, ast.Starred) for item in target.elts + value.elts):
        parts = value.elts
    return [pair for item, part in zip(target.elts, parts) for pair in _targets(item, part)]


def set_to_true(source):
    """Lines of Python that give one of the two fields an expression with a literal true in it."""
    lines = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Dict):
            pairs = [(_name(key), value) for key, value in zip(node.keys, node.values)]
            entry = {name: value for name, value in pairs if name in ("key", "value")}
            if len(entry) == 2:  # an OpenTelemetry attribute: {"key": name, "value": {"boolValue": true}}
                pairs.append((getattr(entry["key"], "value", None), entry["value"]))
        elif isinstance(node, ast.keyword):
            pairs = [(node.arg, node.value)]
        elif isinstance(node, ast.Assign):
            pairs = [pair for target in node.targets for pair in _targets(target, node.value)]
        elif isinstance(node, (ast.AnnAssign, ast.AugAssign, ast.NamedExpr)) and node.value is not None:
            pairs = [(_name(node.target), node.value)]
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            pairs = [(node.name, item) for item in ast.walk(node) if isinstance(item, ast.Return)]
        elif isinstance(node, ast.arguments):
            named = node.posonlyargs + node.args
            pairs = [(item.arg, value) for item, value in [*zip(named[len(named) - len(node.defaults):], node.defaults),
                                                           *zip(node.kwonlyargs, node.kw_defaults)] if value is not None]
        elif isinstance(node, (ast.Call, ast.Tuple, ast.List)):  # setdefault, setattr, get, and a (name, value) pair
            items = node.args if isinstance(node, ast.Call) else node.elts
            pairs = [(name.value, value) for name, value in zip(items, items[1:]) if isinstance(name, ast.Constant)]
            pairs += [(name.value, item.value) for name in items if isinstance(name, ast.Constant)  # add_argument
                      for item in getattr(node, "keywords", ()) if item.arg in ("default", "const")]
        else:
            continue
        lines += [value.lineno for name, value in pairs if _is_authority(name)
                  and any(isinstance(part, ast.Constant) and part.value in (True, "true") for part in ast.walk(value))]
    return lines


def _allows_true(value):
    """True itself, or a JSON Schema, at any depth, with true as its const, its default or in its enum."""
    if isinstance(value, dict):
        return any(value.get(word) is True for word in ("const", "default")) \
            or any(item is True for item in value.get("enum") or ()) or any(map(_allows_true, value.values()))
    return value is True or isinstance(value, list) and any(map(_allows_true, value))


def json_set_to_true(value):
    """Names of the authority fields that a parsed JSON document sets to true, or whose schema names true."""
    if isinstance(value, list):
        return [name for item in value for name in json_set_to_true(item)]
    if not isinstance(value, dict):
        return []
    pairs = [*value.items(), (value.get("key"), value.get("value"))]  # the second form is an OpenTelemetry attribute
    return [name for name, item in pairs if _is_authority(name) and _allows_true(item)] \
        + json_set_to_true(list(value.values()))


def violations(name, text):
    found = IN_TEXT.findall(text)
    if name.endswith(".py"):
        found += set_to_true(text)
    if name.endswith(".json"):
        try:
            found += json_set_to_true(json.loads(text))
        except ValueError:
            pass  # a fixture that is not valid JSON on purpose; the text search has read it
    return found


class DefaultTests(unittest.TestCase):
    def test_every_feature_has_its_tests(self):
        self.assertEqual(sorted(DEFAULTS), [f"F{number:02}" for number in range(1, 20)])
        for feature, names in DEFAULTS.items():
            for name in names:
                with self.subTest(feature=feature, test=name):
                    module, case, method = name.split(".")
                    self.assertTrue(callable(getattr(getattr(importlib.import_module(f"tests.{module}"), case), method)))

    def test_no_product_file_sets_an_authority_field_to_true(self):
        read = 0
        for path in sorted(path for top in PRODUCT for path in (ROOT / top, *(ROOT / top).rglob("*"))
                           if path.is_file()):
            if "__pycache__" in path.parts:
                continue
            try:
                text = path.read_text(encoding="utf-8")
            except UnicodeDecodeError:
                continue  # an image or a font
            read += 1
            with self.subTest(str(path.relative_to(ROOT))):
                self.assertEqual(violations(path.name, text), [])
        self.assertGreater(read, 300)

    def test_the_search_sees_seeded_violations(self):
        for source in ('x = {"executionAuthorization": True}', "f(automaticPromotion=True)", "AUTOMATIC_PROMOTION = True",
                       "self.execution_authorization: bool = field(default=True)", 'x["executionAuthorization"] = not None or True',
                       "def executionAuthorization(self):\n    return True",
                       "async def execution_authorization(self):\n    return True",
                       "def run(request, *, execution_authorization=True): pass", "def run(a, automatic_promotion=True, b=0): pass",
                       "def run(automatic_promotion=True, /): pass", "run = lambda execution_authorization=True: 0",
                       'x.setdefault("executionAuthorization", True)', 'setattr(x, "execution_authorization", True)',
                       'dict([("automaticPromotion", True)])', "a, execution_authorization = 0, True",
                       "a, (b, automatic_promotion) = 0, (0, True)", "a, *execution_authorization = f(True)",
                       "f(execution_authorization := True)", "execution_authorization |= True",
                       'x = {"agent_braid.execution_authorization": lambda v: v is True}',
                       'x.setdefault("agent_braid.execution_authorization", True)',
                       'x.add_argument("-e", "--execution-authorization", default=True)',
                       'x.add_argument("--automatic-promotion", action="store_const", const=True)',
                       'x = {"key": "agent_braid.execution_authorization", "value": {"boolValue": True}}'):
            with self.subTest(source):
                self.assertTrue(set_to_true(source))
        for source in ('x = {"executionAuthorization": False, "other": True}', "def run(execution_authorization, other=True): pass",
                       "def run(*, execution_authorization, other=True): pass", "execution_authorization, other = False, True",
                       'x.setdefault("executionAuthorization", False)', 'x["executionAuthorization"] is True',
                       'x = {"agent_braid.execution_authorization": lambda v: v is False}',
                       'x.add_argument("--execution-authorization", default=False, required=True)',
                       'x = {"key": "agent_braid.execution_authorization", "value": {"boolValue": False}, "other": True}'):
            with self.subTest(source):
                self.assertEqual(violations("a.py", source), [])
        for text in ('"executionAuthorization": true', "automaticPromotion = true", '"automaticPromotion": {"const": true}',
                     "execution_authorization = true", "AUTOMATIC_PROMOTION=1", 'execution_authorization: "true"',
                     "--execution-authorization=true", r'"{\"executionAuthorization\":true}"',
                     r'"{\"executionAuthorization\": {\"const\": true}}"', "executionAuthorization: {type: 'boolean', default: true}",
                     '"executionAuthorization": {"type": "boolean", "enum": [false, true]}'):
            with self.subTest(text):
                self.assertTrue(violations("a.txt", text))
        for text in ('"executionAuthorization": {"const": false}, "other": true', "execution_authorization = false\nother = true"):
            with self.subTest(text):
                self.assertEqual(violations("a.txt", text), [])
        for schema in ({"type": "boolean", "const": True}, {"type": "boolean", "default": True}, {"enum": [False, True]},
                       {"items": {"type": "string"}, "anyOf": [{"type": "null"}, {"const": True}]}, True):
            with self.subTest(schema):
                self.assertEqual(json_set_to_true({"properties": [{"executionAuthorization": schema}]}), ["executionAuthorization"])
                self.assertTrue(violations("a.json", json.dumps({"execution_authorization": schema})))
        for value, found in ((True, ["agent_braid.execution_authorization"]), (False, [])):
            attribute = {"key": "agent_braid.execution_authorization", "value": {"boolValue": value}}
            with self.subTest(attribute):
                self.assertEqual(violations("a.json", json.dumps({"attributes": [attribute]})), found)
        self.assertEqual(violations("a.json", '{"executionAuthorization": {"type": "boolean", "const": false}, "b": true}'), [])


if __name__ == "__main__":
    unittest.main()
