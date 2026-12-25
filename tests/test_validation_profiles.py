# SPDX-License-Identifier: AGPL-3.0-only
"""Tests for conservative, proportional validation planning."""

import contextlib
import io
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from scripts.capture_feature_evidence import redact_machine_paths
from scripts import validate_change as validation


ROOT = Path(__file__).resolve().parents[1]


class ValidationProfileTests(unittest.TestCase):
    def test_effectful_workload_lab_has_owned_sensitive_controls(self):
        # Workload lab tests run in full-tests; the scientific-controls command
        # exercises the separate SPEC lab, so the rule must not claim it.
        rule = next(rule for rule in validation.RULES if rule.domain == "effectful-workload-lab")
        self.assertEqual(rule.commands, ("full-tests", "contracts"))
        for path in ("research/workload_lab/model.py", "research/workload_lab/evidence.py",
                     "research/workload_lab/SEMANTICS.md", "examples/workload-lab/manifest.json",
                     "scripts/run_effectful_workload_experiment.py",
                     "tests/test_effectful_workload_lab.py", "tests/test_effectful_workload_model.py"):
            with self.subTest(path=path):
                plan = validation.build_plan([path], "quick")
                self.assertIn("effectful-workload-lab", plan.impact.domains)
                self.assertEqual(plan.effective_profile, "sensitive")
                self.assertIn("full-tests", plan.commands)
                self.assertIn("contracts", plan.commands)
                self.assertFalse(plan.impact.unknown_paths)
                self.assertFalse(plan.impact.spec_kit_integration)
                self.assertTrue(plan.impact.boundaries)

    def test_claude_workflow_gate_has_named_sensitive_domain_with_host_boundary(self):
        for path in ("integrations/agent-braid/plugin/workflows/braid-gate.js",
                     "tests/test_claude_workflow_gate.py",
                     "tests/claude_workflow_gate_helpers.py",
                     "tests/fixtures/claude_workflow_gate/harness.mjs",
                     "docs/tooling/CLAUDE_WORKFLOWS.md"):
            with self.subTest(path=path):
                plan = validation.build_plan([path], "quick")
                self.assertIn("claude-workflow-gate", plan.impact.domains)
                self.assertEqual(plan.effective_profile, "sensitive")
                self.assertIn("full-tests", plan.commands)
                self.assertFalse(plan.impact.unknown_paths)
                boundary = " ".join(plan.impact.boundaries).lower()
                self.assertIn("host verification", boundary)
                self.assertIn("release acceptance", boundary)
        rule = next(item for item in validation.RULES if item.domain == "claude-workflow-gate")
        self.assertEqual(rule.commands, ("full-tests",))

    def test_activity_viewer_has_named_sensitive_domain_with_read_only_boundary(self):
        for path in ("agent_braid/view_loom.py", "tests/test_view_loom.py",
                     "tests/fixtures/view/loom/event.json",
                     "integrations/agent-braid-view/README.md", "examples/view/demo.json",
                     "docs/tooling/VIEWER.md",
                     "specs/061-activity-viewer/contracts/host-parity.md"):
            with self.subTest(path=path):
                plan = validation.build_plan([path], "quick")
                self.assertIn("activity-viewer", plan.impact.domains)
                self.assertEqual(plan.effective_profile, "sensitive")
                self.assertIn("full-tests", plan.commands)
                self.assertFalse(plan.impact.unknown_paths)
        rule = next(item for item in validation.RULES if item.domain == "activity-viewer")
        self.assertEqual(rule.commands, ("full-tests",))
        boundary = rule.boundary.lower()
        for phrase in ("read-only", "host verification", "vendored-license adoption",
                       "release acceptance"):
            self.assertIn(phrase, boundary)

    def test_notices_companion_has_named_sensitive_domain_with_host_boundary(self):
        for path in ("integrations/agent-braid-notify/hooks/hooks.json",
                     "integrations/agent-braid-notify/scripts/notify-hook.sh",
                     "tests/test_notify_companion.py", "tests/fixtures/notify/builtin-tools.json"):
            with self.subTest(path=path):
                plan = validation.build_plan([path], "quick")
                self.assertEqual(plan.impact.domains, ("notices-companion",))
                self.assertEqual(plan.effective_profile, "sensitive")
                self.assertIn("full-tests", plan.commands)
                self.assertFalse(plan.impact.unknown_paths)
        boundary = next(item for item in validation.RULES if item.domain == "notices-companion").boundary.lower()
        for phrase in ("advisory", "host observation", "security review", "release acceptance"):
            self.assertIn(phrase, boundary)

    def test_activity_viewer_adapter_inputs_escalate_to_full_tests(self):
        for path in ("agent_braid/analysis.py", "agent_braid/git_replay.py",
                     "agent_braid/runtime_scheduler.py", "agent_braid/runtime_policy.py",
                     "agent_braid/git_runtime.py", "agent_braid/ownership.py",
                     "agent_braid/ownership_cli.py", "schemas/0.3.0-experimental/example.schema.json",
                     "specs/052-claude-workflow-gate/contracts/braid-gate-result.schema.json",
                     "agent_braid/tooling_host_events.py",
                     "agent_braid/tooling_incremental_usage.py"):
            with self.subTest(path=path):
                plan = validation.build_plan([path], "quick")
                self.assertEqual(plan.effective_profile, "sensitive")
                self.assertIn("full-tests", plan.commands)
                self.assertFalse(plan.impact.unknown_paths)

    def test_forecasting_has_owned_sensitive_domain_and_separate_model_gates(self):
        for path in ('agent_braid/forecast_worker.py','tests/test_forecast_mcp.py','scripts/reproduce_forecast_cpu.py','docs/forecast/OPERATIONS.md'):
            plan=validation.build_plan([path],'quick')
            self.assertIn('local-forecasting',plan.impact.domains)
            self.assertEqual('sensitive',plan.effective_profile)
            self.assertFalse(plan.impact.unknown_paths)
            self.assertFalse(plan.impact.spec_kit_integration)
            self.assertIn('full-tests',plan.commands)
            self.assertTrue(plan.impact.boundaries)

    def test_product_tooling_selects_owned_sensitive_checks_and_separate_capture(self):
        for path in ("agent_braid/cli.py", "agent_braid/tooling_mcp.py", "tests/test_tooling_install.py",
                     "integrations/agent-braid/skills/agent-braid-evidence/SKILL.md",
                     "integrations/agent-braid/hosts.json", "examples/tooling/fixtures/analyze-1.json", "docs/tooling/INSTALL.md",
                     "agent_braid/plugin_registry.py", "tests/test_plugin_package.py", "install.sh",
                     "scripts/build_native_plugin.py", "scripts/reproduce_native_plugin.py"):
            with self.subTest(path=path):
                plan = validation.build_plan([path], "quick")
                self.assertIn("ai-tooling", plan.impact.domains)
                self.assertEqual(plan.effective_profile, "sensitive")
                self.assertFalse(plan.impact.unknown_paths)
                self.assertFalse(plan.impact.spec_kit_integration)
                self.assertIn("full-tests", plan.commands)
                self.assertTrue(plan.impact.boundaries)
        for path in ("build_support.py", "MANIFEST.in", "requirements-build.txt", "requirements-native-plugin.txt"):
            plan = validation.build_plan([path], "quick")
            self.assertIn("supply-chain", plan.impact.domains)
            self.assertEqual(plan.effective_profile, "sensitive")
            self.assertFalse(plan.impact.unknown_paths)

    def test_decision_and_contextual_changes_select_full_sensitive_controls(self):
        for path, domain in (("agent_braid/system_one_cli.py", "system-one-core"),
                             ("agent_braid/_advice_scope.py", "system-one-core"),
                             ("agent_braid/_system_one_stage_manifest.py", "system-one-core"),
                             ("agent_braid/mcp_advice.py", "system-one-core"),
                             ("agent_braid/cli.py", "system-one-core"),
                             ("tests/test_system_one_concurrency.py", "system-one-core"),
                             ("research/contextual_lab/checker.py", "contextual-finite-checker"),
                             ("research/proofs/anchored.md", "contextual-finite-checker")):
            with self.subTest(path=path):
                plan = validation.build_plan([path], "quick")
                self.assertIn(domain, plan.impact.domains)
                self.assertEqual(plan.effective_profile, "sensitive")
                self.assertIn("full-tests", plan.commands)
                self.assertTrue(plan.impact.boundaries)
                self.assertFalse(plan.impact.unknown_paths)
                self.assertFalse(plan.impact.spec_kit_integration)
                self.assertNotIn("spec-kit-integration", plan.commands)
                if domain == "contextual-finite-checker":
                    self.assertIn("scientific-controls", plan.commands)

    def test_system_one_shadow_paths_route_to_the_system_one_core_rule(self):
        for path in ("agent_braid/system_one_shadow.py", "agent_braid/system_one_cli.py",
                     "tests/test_system_one_shadow.py", "tests/test_system_one_shadow_boundaries.py",
                     "tests/test_system_one_cli.py"):
            with self.subTest(path=path):
                plan = validation.build_plan([path], "quick")
                self.assertEqual(plan.impact.domains, ("system-one-core",))
                self.assertEqual(plan.effective_profile, "sensitive")
                self.assertIn("full-tests", plan.commands)
                self.assertFalse(plan.impact.unknown_paths)
                self.assertFalse(plan.impact.spec_kit_integration)
                self.assertTrue(any("shadow" in boundary for boundary in plan.impact.boundaries))

    def test_classification_is_deterministic_and_unknown_paths_fail_closed(self):
        first = validation.classify(["README.md", "new-area/input.bin", "README.md"])
        second = validation.classify(["new-area/input.bin", "README.md"])
        self.assertEqual(first, second)
        self.assertEqual(first.paths, ("README.md", "new-area/input.bin"))
        self.assertEqual(first.unknown_paths, ("new-area/input.bin",))
        self.assertTrue(first.sensitive)
        self.assertTrue(first.spec_kit_integration)
        plan = validation.build_plan(first.paths, "quick")
        self.assertEqual(plan.effective_profile, "sensitive")
        self.assertIn("full-tests", plan.commands)
        self.assertIn("spec-kit-integration", plan.commands)
        self.assertTrue(validation.classify(
            ["scripts/restore_public_spec_history.py"]
        ).spec_kit_integration)
        equivalence = validation.classify(["scripts/history_equivalence.py"])
        self.assertTrue(equivalence.sensitive)
        self.assertTrue(equivalence.spec_kit_integration)
        self.assertIn("governance-release", equivalence.domains)
        ci_tests = validation.classify(["tests/test_ci_validation.py"])
        self.assertEqual(ci_tests.domains, ("validation-process",))
        self.assertTrue(ci_tests.sensitive)
        self.assertFalse(ci_tests.spec_kit_integration)

    def test_quick_profile_runs_only_invariants_and_affected_domains(self):
        editorial = validation.build_plan(["README.md"], "quick")
        self.assertEqual(editorial.effective_profile, "quick")
        self.assertEqual(editorial.commands, validation.BASE_COMMANDS)
        self.assertNotIn("full-tests", editorial.commands)
        self.assertNotIn("spec-kit-integration", editorial.commands)

        # The activity viewer reads analysis and replay reports, so these two
        # modules escalate to the full tests alongside their own domains.
        runtime = validation.build_plan(["agent_braid/analysis.py"], "quick")
        self.assertEqual(runtime.effective_profile, "sensitive")
        self.assertIn("runtime-analysis", runtime.impact.domains)
        self.assertIn("activity-viewer", runtime.impact.domains)
        self.assertIn("contracts", runtime.commands)
        self.assertIn("full-tests", runtime.commands)
        self.assertNotIn("spec-kit-integration", runtime.commands)

        replay = validation.build_plan(["agent_braid/git_replay.py"], "quick")
        self.assertEqual(replay.effective_profile, "sensitive")
        self.assertIn("git-replay", replay.impact.domains)
        self.assertIn("activity-viewer", replay.impact.domains)
        self.assertIn("full-tests", replay.commands)
        self.assertIn("contracts", replay.commands)

        reduction = validation.build_plan(["agent_braid/git_partial_order.py"], "quick")
        self.assertEqual(reduction.effective_profile, "quick")
        self.assertIn("git-partial-order-tests", reduction.commands)
        self.assertIn("contracts", reduction.commands)

        issue_template = validation.build_plan([".github/ISSUE_TEMPLATE/bug.yml"], "quick")
        self.assertEqual(issue_template.effective_profile, "quick")
        self.assertNotIn("spec-kit-integration", issue_template.commands)

        failed = subprocess.CompletedProcess(["ignored"], 7)
        with patch("scripts.validate_change.subprocess.run", return_value=failed) as run:
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(validation.execute(editorial, "develop", None), 7)
            self.assertEqual(run.call_count, 1)

    def test_runtime_paths_select_owned_sensitive_checks(self):
        paths = ["agent_braid/git_runtime.py", "tests/test_git_runtime.py",
                 "scripts/reproduce_m4_runtime.py", "examples/runtime/reproduction.json"]
        impact = validation.classify(paths)
        self.assertIn("git-runtime", impact.domains)
        self.assertFalse(impact.unknown_paths)
        self.assertFalse(impact.spec_kit_integration)
        plan = validation.build_plan(paths, "quick")
        self.assertEqual(plan.effective_profile, "sensitive")
        self.assertIn("full-tests", plan.commands)
        self.assertNotIn("spec-kit-integration", plan.commands)

    def test_autonomous_tracks_keep_sensitive_boundaries_without_agent_matrix(self):
        paths = {
            "scripts/check_predictor_readiness.py": "predictor-preparation",
            "agent_braid/native_predictor.py": "predictor-preparation",
            "agent_braid/trace_adapter.py": "recorded-trace-import",
            "agent_braid/cli.py": "recorded-trace-import",
            "research/adoption/evidence-program/program.py": "adoption-evidence-program",
            "scripts/check_runtime_refinement.py": "runtime-refinement-assessment",
        }
        for path, domain in paths.items():
            with self.subTest(path=path):
                plan = validation.build_plan([path], "quick")
                self.assertIn(domain, plan.impact.domains)
                self.assertFalse(plan.impact.unknown_paths)
                self.assertFalse(plan.impact.spec_kit_integration)
                self.assertTrue(plan.impact.boundaries)
                self.assertEqual(plan.effective_profile, "sensitive")
                self.assertIn("full-tests", plan.commands)
                self.assertNotIn("spec-kit-integration", plan.commands)

    def test_pr_profile_retains_complete_repository_gate(self):
        plan = validation.build_plan(["README.md"], "pr")
        required = {
            "repository", "contracts", "release-records", "publication",
            "m0-closure", "m1-closure", "m05-closure", "research-radar",
            "adoption-tracks", "market-model", "cli-smoke", "full-tests",
            "scientific-controls", "spec-kit-structure", "spec-kit-render",
            "constitution-replica", "whitespace",
        }
        self.assertEqual(set(plan.commands), required)
        self.assertNotIn("spec-kit-integration", plan.commands)
        for forbidden in ("capture", "freeze", "approve", "clean-room"):
            self.assertFalse(any(forbidden in command for command in plan.commands))

        portable = validation.build_plan(["README.md"], "pr", portable=True)
        for private_closure in ("m0-closure", "m1-closure", "m05-closure"):
            self.assertNotIn(private_closure, portable.commands)
        self.assertIn("publication", portable.commands)

    def test_specialist_matrix_is_limited_to_owned_inputs(self):
        for path in (
            ".specify/templates/overrides/guardrails.md",
            ".agents/skills/speckit-plan/SKILL.md",
            ".claude/skills/speckit-plan/SKILL.md",
            "scripts/spec_kit.py",
            "requirements-speckit.txt",
        ):
            with self.subTest(path=path):
                plan = validation.build_plan([path], "quick")
                self.assertEqual(plan.effective_profile, "sensitive")
                self.assertIn("spec-kit-integration", plan.commands)

        for path in ("CONSTITUTION.md", "research/lab/model.py", "schemas/example.json"):
            with self.subTest(path=path):
                plan = validation.build_plan([path], "quick")
                self.assertEqual(plan.effective_profile, "sensitive")
                self.assertNotIn("spec-kit-integration", plan.commands)

    def test_evidence_boundaries_are_deferred_and_non_authorizing(self):
        plan = validation.build_plan([
            "docs/releases/example.md", "specs/010-risk-validation/assurance.json",
            "research/lab/model.py",
        ], "quick")
        self.assertTrue(plan.impact.boundaries)
        record = validation.plan_record(plan, "develop", None)
        rendered = validation.render_text(record)
        self.assertIn("not executed", rendered)
        self.assertIn("not evidence capture", rendered)
        self.assertNotIn("independently validated", rendered)
        command_text = " ".join(
            argument for item in record["commands"] for argument in item["argv"]
        )
        self.assertNotIn("run_m0_clean_room", command_text)
        self.assertNotIn("run_m1_clean_room", command_text)
        self.assertNotIn("run_public_preview_clean_room", command_text)

    def test_ci_parallelizes_complete_gates_and_conditions_only_specialists(self):
        workflow = (ROOT / ".github/workflows/validate.yml").read_text(encoding="utf-8")
        for job in ("classify:", "invariants:", "tests:", "governance_science:",
                    "spec_kit:", "spec_kit_integration:", "validate:"):
            self.assertIn(job, workflow)
        self.assertIn("python3 -m scripts.test_shards --run --shard ${{ matrix.shard }}", workflow)
        self.assertIn("needs.classify.outputs.spec_kit_integration != 'false'", workflow)
        self.assertIn("scripts/test_spec_kit_integration.py", workflow)
        self.assertEqual(3, workflow.count("run: python3 scripts/restore_public_spec_history.py"))
        integration = workflow.index("spec_kit_integration:")
        condition = workflow.index("needs.classify.outputs.spec_kit_integration != 'false'")
        self.assertGreater(condition, integration)
        self.assertIn('allowed = ("success",) if selected == "true"', workflow)
        self.assertIn("name: validate", workflow)

    def test_explicit_paths_bypass_git_and_github_output_is_stable(self):
        plan = validation.build_plan(["README.md"], "quick")
        record = validation.plan_record(plan, "develop", "a" * 40)
        self.assertNotIn(str(ROOT), str(record))
        self.assertEqual(validation.render_github(record).splitlines(), [
            "effective_profile=quick",
            "sensitive=false",
            "spec_kit_integration=false",
            "unknown_paths=false",
            "changed=true",
        ])

    def test_changed_paths_include_untracked_files_only_for_working_tree(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            subprocess.run(["git", "-C", str(root), "init", "-q"], check=True)
            subprocess.run(["git", "-C", str(root), "config", "user.name", "Test"], check=True)
            subprocess.run(["git", "-C", str(root), "config", "user.email", "test@example.com"], check=True)
            (root / "README.md").write_text("initial\n", encoding="utf-8")
            subprocess.run(["git", "-C", str(root), "add", "README.md"], check=True)
            subprocess.run(["git", "-C", str(root), "commit", "-qm", "initial"], check=True)
            base = validation.git_output(["rev-parse", "HEAD"], root).strip()
            (root / "README.md").write_text("changed\n", encoding="utf-8")
            (root / "new.md").write_text("new\n", encoding="utf-8")
            self.assertEqual(validation.changed_paths(base, root=root), ("README.md", "new.md"))
            self.assertEqual(validation.changed_paths(base, base, root), ())

    def test_invalid_explicit_paths_are_rejected(self):
        for path in ("", ".", "../outside", "/absolute"):
            with self.subTest(path=path), self.assertRaises(ValueError):
                validation.classify([path])

    def test_git_revisions_resolve_to_immutable_commits(self):
        resolved = validation.resolve_commit("HEAD")
        self.assertEqual(len(resolved), 40)
        with self.assertRaises(ValueError):
            validation.resolve_commit("--output=/tmp/not-a-revision")

    def test_evidence_output_redacts_the_local_repository_path(self):
        value = f"command ran in {ROOT}/scripts"
        redacted = redact_machine_paths(value)
        self.assertNotIn(str(ROOT), redacted)
        self.assertIn("<repository>/scripts", redacted)


if __name__ == "__main__":
    unittest.main()
