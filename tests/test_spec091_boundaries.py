# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-091 boundaries of the gate B laboratory (T003: REQ-021, REQ-031, REQ-045) and its lever builds (T004: REQ-023,
REQ-043).

The gate refusals are the SPEC-090 T008 runner refusals (`lightning_runner.check_run_gate`, `parent_gate`), called
unchanged; nothing here spends quota or starts a host.
"""
import argparse
import contextlib
import io
import json
import subprocess
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from agent_braid import lightning_config as config
from agent_braid import lightning_hosts as hosts
from agent_braid import lightning_runner as runner
from scripts import spec069_native_runs as driver
from agent_braid import lightning_levers as levers
from scripts import spec079_freeze as freeze
from tests.test_lightning_runner import RunGateFixture
from tests.test_spec091_levers import (ADR_0038, CANONICAL_SKILL, ROOT, TOOLING_MCP, _Temp, arm, make_build,
                                      rewrite_inventory, sha256_file)

GATE_B = 'spec091-gate-b'
RUN_ID = 'gate-b-pilot-1'
KEY_VALUE = 'sk-ant-api03-NOT-A-REAL-KEY-0000000000'


def lab_args(fx=None, **override):
    value = {'lab': GATE_B, 'auth': 'token', 'hosts': 'claude-code', 'fake_hosts': False, 'extra_env': [],
             'no_os_sandbox': False, 'real_home': None,
             'gate_freeze': fx.gate('T008').freeze if fx else None, 'gate_task': 'T008', 'run_id': RUN_ID}
    return argparse.Namespace(**{**value, **override})


def refusal(test, args, environ=None, root=None):
    with test.assertRaises(runner.RunnerError) as caught:
        driver.gate_b_preflight(args, environ or {}, root=root or driver.ROOT)
    return caught.exception


def parse_error(argv):
    with contextlib.redirect_stderr(io.StringIO()) as err, unittest.TestCase().assertRaises(SystemExit):
        driver.parse_args(argv)
    return err.getvalue()


class BoundaryTests(unittest.TestCase):
    def test_subscription_only(self):  # SC-022, REQ-021
        for name in ('ANTHROPIC_API_KEY', 'OPENAI_API_KEY', 'ANTHROPIC_BASE_URL'):
            with self.subTest(name=name):
                error = refusal(self, lab_args(fake_hosts=True), {name: KEY_VALUE, 'HOME': '/x'})
                self.assertEqual(error.code, 'paid-route-refused')
                self.assertNotIn(KEY_VALUE, str(error))  # names only, never the value
        self.assertEqual(refusal(self, lab_args(auth='key', fake_hosts=True)).code, 'paid-route-refused')
        # a reusable sign-in profile would keep the co-installed skills: only the disposable token route
        self.assertEqual(refusal(self, lab_args(auth='subscription', fake_hosts=True)).code, 'lab-auth-unsupported')
        # a provider route smuggled through --extra-env is refused like one in the environment
        for item in ('ANTHROPIC_BASE_URL=https://proxy', f'ANTHROPIC_AUTH_TOKEN={KEY_VALUE}', 'CLAUDE_CODE_USE_BEDROCK=1',
                     f'OTHER_API_KEY={KEY_VALUE}'):
            with self.subTest(item=item.split('=')[0]):
                error = refusal(self, lab_args(fake_hosts=True, extra_env=[item]))
                self.assertEqual(error.code, 'paid-route-refused')
                self.assertNotIn(KEY_VALUE, str(error))
        self.assertEqual(refusal(self, lab_args(hosts='claude-code,codex', fake_hosts=True)).code,
                         'lab-host-unsupported')
        self.assertEqual(driver.gate_b_preflight(lab_args(fake_hosts=True), {'HOME': '/x'})['gate'], None)
        self.assertIsNone(driver.gate_b_preflight(argparse.Namespace(lab='spec069'), {'ANTHROPIC_API_KEY': 'k'}))
        base = ['--lab', GATE_B, '--hosts', 'claude-code', '--co-skills-dir', '/tmp/skills']
        self.assertIn('--auth token', parse_error([*base, '--auth', 'key']))
        self.assertIn('--auth token', parse_error([*base, '--auth', 'subscription', '--auth-profile-dir', '/tmp/a']))
        self.assertIn('claude-code', parse_error(['--lab', GATE_B, '--auth', 'token', '--co-skills-dir', '/tmp/s']))
        self.assertIn('--co-skills-dir', parse_error(['--lab', GATE_B, '--auth', 'token', '--hosts', 'claude-code']))
        self.assertIn('--probe-schema', parse_error([*base, '--auth', 'token', '--probe-schema', '--arm', 'final']))
        self.assertIn('--no-os-sandbox', parse_error([*base, '--auth', 'token', '--no-os-sandbox']))
        self.assertIn('--real-home', parse_error([*base, '--auth', 'token', '--real-home', '/tmp/h']))
        args = driver.parse_args([*base, '--auth', 'token'])
        self.assertEqual(args.lab, GATE_B)
        self.assertEqual(driver.parse_args([]).lab, 'spec069')

    def test_no_llm_judge(self):  # SC-032, REQ-031
        for component in ('llm-judge', 'model-graded', 'judge'):
            value = config.defaults()
            value['reward']['components'] = ['schema', component]
            with self.subTest(component=component), self.assertRaises(config.ConfigError) as caught:
                config.validate(value)
            self.assertEqual(caught.exception.code, 'config-enum')
        self.assertEqual(config.FIELDS['reward']['components'][1], ('schema', 'd4', 'canary'))
        self.assertEqual(config.FIELDS['reward']['gate'][1], ('d4-holdout',))

    def test_owner_yes_and_simulation_hash_required(self):  # SC-056, REQ-045
        with tempfile.TemporaryDirectory() as tmp:
            fx = RunGateFixture(Path(tmp), 'SPEC-091', ('T007',))
            # no owner yes line: refused before any rollout, naming the missing line
            error = refusal(self, lab_args(fx), root=fx.root)
            self.assertEqual(error.code, 'owner-yes-missing')
            self.assertIn(f'SPEC-091 T008 run={RUN_ID}', str(error))
            fx.yes(fx.line(task='T008', run_id=RUN_ID))
            # a second protocol that does not carry the T007 simulation record hash
            fx.write_protocol(carried=[])
            fx.yes(fx.line(task='T008', run_id=RUN_ID))
            error = refusal(self, lab_args(fx), root=fx.root)
            self.assertEqual(error.code, 'simulation-record-missing')
            self.assertIn('T007', str(error))
            fx.write_protocol()
            fx.yes(fx.line(task='T008', run_id=RUN_ID))
            # both present: a list without the owner's approval is still refused (OD-5)
            with patch.object(hosts, 'GATE_B_APPROVAL', None):
                self.assertEqual(refusal(self, lab_args(fx), root=fx.root).code, 'lab-unapproved')
            # approved (2026-11-29): only the drift session is missing
            self.assertEqual(refusal(self, lab_args(fx), root=fx.root).code, 'drift-session-required')
            for weakened in ({'no_os_sandbox': True}, {'real_home': Path('/tmp/h')}):
                with self.subTest(weakened=sorted(weakened)):
                    self.assertEqual(refusal(self, lab_args(fx, **weakened), root=fx.root).code,
                                     'lab-containment-weakened')
            for missing in ({'gate_freeze': None}, {'gate_task': None}, {'run_id': None}):
                with self.subTest(missing=sorted(missing)):
                    self.assertIn(refusal(self, lab_args(fx, **missing), root=fx.root).code,
                                  ('protocol-not-frozen', 'owner-yes-missing'))

    def test_real_run_needs_the_drift_session_even_when_approved(self):  # SPEC-090 T012 stays in force
        with tempfile.TemporaryDirectory() as tmp:
            fx = RunGateFixture(Path(tmp), 'SPEC-091', ('T007',))
            fx.yes(fx.line(task='T008', run_id=RUN_ID))
            error = refusal(self, lab_args(fx), {'HOME': '/x'}, root=fx.root)  # the recorded approval
            self.assertEqual(error.code, 'drift-session-required')
            self.assertIn(RUN_ID, str(error))  # the gate and the approval held: only the drift session is missing

    def test_levers_not_default(self):  # SC-026, REQ-025 (a)
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            self.assertEqual(levers.release_problems(make_build(base / 'shipped')), [])  # control: no lever, no problem
            for flag in levers.BUILDABLE:
                with self.subTest(lever=flag):
                    plugin = make_build(base / flag)
                    levers.build_arm(plugin, arm(flag))
                    problems = levers.release_problems(plugin)
                    self.assertTrue(any('REQ-025' in item for item in problems), problems)
            for flag in levers.BUILDABLE:  # no promotion record exists to lift it: removing the markers still fails
                with self.subTest(markers_removed=flag):
                    plugin = make_build(base / f'bare-{flag}')
                    levers.build_arm(plugin, arm(flag))
                    provenance = json.loads((plugin / 'provenance.json').read_text(encoding='utf-8'))
                    provenance.pop('laboratory')
                    (plugin / 'provenance.json').write_text(json.dumps(provenance), encoding='utf-8')
                    rewrite_inventory(plugin)
                    self.assertTrue(levers.release_problems(plugin), flag)

    def test_levers_scoped_to_claude_code(self):  # SC-053, REQ-025 (b)
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            for host in ('codex', 'opencode'):  # no non-regression measurement exists for either
                for flag in levers.BUILDABLE:
                    with self.subTest(host=host, lever=flag), self.assertRaises(levers.LeverError) as caught:
                        levers.build_arm(make_build(base / f'{host}-{flag}', hosts=('claude', host)), arm(flag, host=host))
                    self.assertIn('claude-code only', str(caught.exception))
            plugin = make_build(base / 'multi-host', hosts=('claude', 'codex', 'opencode'))
            levers.build_arm(plugin, arm('alwaysLoad'))  # a claude-code arm on a shared package is not releasable
            self.assertTrue(levers.release_problems(plugin))


class LeverBoundaryTests(_Temp):
    """REQ-023 / REQ-043: the SPEC-079 bound files stay byte-identical through every lever build. Since the
    SPEC-079 amendment of 2026-12-24 the five product files are bound as the pinned commit holds them, and checked
    in the plugin a v4 run builds; the other nine are compared with the working tree."""

    def test_spec079_bound_files_match_the_v4_freeze(self):
        # The SPEC-079 dated re-freeze (2026-11-29) lets the analyze skill hold its frozen digest or the one amended
        # digest (SPEC-080 T014 front matter); every other bound file holds its frozen digest only.
        record = freeze.load(ROOT)
        accepted = freeze.accepted(record)
        self.assertEqual(accepted[freeze.SKILL], {record["files"][freeze.SKILL],
                                                  "c1c9c5e8a5bd9b3dc18cbfd12d220541f3e40559065860c4dcdc14978310fa41"})
        self.assertEqual(record["files"][freeze.SKILL],
                         "8fb7c5cd75004b85a7064c69abc718c15ee50db580c648d3c06e80721409002f")
        for path in freeze.BOUND:
            if path != freeze.SKILL:
                self.assertEqual(accepted[path], {record["files"][path]}, path)
        self.assertIn("agent_braid/tooling_mcp.py", freeze.PRODUCT)
        self.assertIn(freeze.SKILL, freeze.PRODUCT)
        for path in freeze.BOUND:
            if path not in freeze.PRODUCT:  # read from the checkout by a run, so compared with the working tree
                self.assertEqual(freeze.sha256(ROOT, path), record["files"][path], path)

    def test_mutation_control_any_other_bytes_of_a_bound_file_fail_the_freeze(self):
        paths = (*freeze.BOUND, *freeze.RECORDS, *freeze.frozen_paths(ROOT), freeze.FREEZE)
        for path in freeze.BOUND:  # includes agent_braid/tooling_mcp.py and the analyze skill
            with self.subTest(path), tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                for copied in paths:
                    (root / copied).parent.mkdir(parents=True, exist_ok=True)
                    (root / copied).write_bytes((ROOT / copied).read_bytes())
                record = freeze.check_freeze(root)
                self.assertEqual(record["commit"], freeze.load(ROOT)["commit"])
                with (root / path).open("ab") as handle:
                    handle.write(b"\n")
                edited = freeze.sha256(root, path)
                self.assertNotIn(edited, freeze.accepted(freeze.load(root))[path])
                if path not in freeze.PRODUCT:
                    with self.assertRaisesRegex(freeze.FreezeError, "differs from the v4 freeze"):
                        freeze.check_freeze(root)
                    continue
                # a product file: the checkout copy is not what a v4 run measures, so the freeze holds; the same
                # bytes inside the built plugin are refused
                self.assertEqual(freeze.check_freeze(root), record)
                built = root / "built/plugins/agent-braid"
                target = built / "runtime/macos-arm64" / freeze.SITE_PACKAGES / (
                    freeze.BUNDLED_SKILL if path == freeze.SKILL else path)
                target.parent.mkdir(parents=True)
                target.write_bytes((root / path).read_bytes())
                self.assertTrue(any(problem.startswith(path) and "differs from the v4 freeze" in problem
                                    for problem in freeze.built_problems(built, record)), path)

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


# --- T011: the 2x2 freeze check (REQ-013, REQ-044, REQ-046 / SC-014, SC-046, SC-057) -------------------------------

from agent_braid import lightning_gate_b as gate_b  # noqa: E402
from scripts import spec091_freeze as freeze_2x2  # noqa: E402

# The decided draft as it stood before the 2026-12-03 freeze (D1 and D2 decided on 2026-12-02).
DRAFT_2X2 = (ROOT / 'tests/fixtures/spec091-factorial-2x2-protocol-draft.txt').read_text('utf-8')
# The same protocol with the two owner decisions open again, as placeholders: the refusals still need a test.
PLACEHOLDER_2X2 = DRAFT_2X2.replace('"decisiveCell": "use-case-first/present"', '"decisiveCell": "DECISIVE-CELL-D1"') \
    .replace('"analysis": "exact-mcnemar"', '"analysis": "ANALYSIS-D2"')
# One deletion per element the T011 task line names: (expected code, text removed from the draft).
OMISSIONS = (
    ('freeze-within-item', '**Within-item design.**'),
    ('freeze-seeded-blocks', '**Seeded interleaved blocks.**'),
    ('freeze-contrasts', '**Description main effect:**'),
    ('freeze-contrasts', '**Hook main effect:**'),
    ('freeze-contrasts', '- **Interaction:**'),
    ('freeze-decisive-cell', '## Decisive cell (REQ-044)'),
    ('freeze-fallback', 'Preregistered here, before any data.'),
    ('freeze-analysis', '**T007 analysis.**'),
    ('freeze-holm', '**Recall main effects, Holm.**'),
    ('freeze-fp-noninferiority', '**False-positive noninferiority per effect.**'),
    ('freeze-tost', '**Interaction, TOST.**'),
    ('freeze-hypotheses', '- **H1**'),
    ('freeze-hypotheses', '- **H2**'),
    ('freeze-futility', '**Floor:** 0.5.'),
    ('freeze-futility', '**Counting rules:**'),
    ('freeze-futility', 'its `futility.arms`'),
    ('freeze-futility', '**Stop** if every bound read is below 0.5'),
    ('freeze-futility', '**continue** if any bound read is at or above 0.5'),
    ('freeze-futility', '**no outcome** if nothing gives a reading'),
    ('freeze-futility', 'a hook cell whose context never appears'),
    ('freeze-futility-refusal', '**Binding stop:**'),
)


def codes(text, frozen=False):
    return {code for code, _ in freeze_2x2.check_text(text, frozen=frozen)[0]}


class FreezeCheckTests(unittest.TestCase):
    """T011: `python -m scripts.spec091_freeze --check` refuses a 2x2 protocol that omits any named element."""

    def write_root(self, text):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        (root / freeze_2x2.PROTOCOL).parent.mkdir(parents=True)
        (root / freeze_2x2.PROTOCOL).write_text(text, 'utf-8')
        return root

    def test_the_placeholders_differ_from_the_decided_draft(self):
        self.assertNotEqual(PLACEHOLDER_2X2, DRAFT_2X2)
        self.assertEqual(PLACEHOLDER_2X2.count('DECISIVE-CELL-D1') + PLACEHOLDER_2X2.count('ANALYSIS-D2'), 2)

    def test_the_draft_passes_and_reports_open_decisions(self):
        self.assertEqual(freeze_2x2.check_text(DRAFT_2X2, frozen=False), ([], []))  # decided, not frozen
        problems, open_decisions = freeze_2x2.check_text(PLACEHOLDER_2X2, frozen=False)
        self.assertEqual(problems, [])
        self.assertEqual(open_decisions, ['D1', 'D2'])
        root = self.write_root(PLACEHOLDER_2X2)
        value = freeze_2x2.check(root, items=False)
        self.assertEqual((value['frozen'], value['problems'], value['openDecisions']), (False, [], ['D1', 'D2']))
        # --require-frozen fails until the freeze
        self.assertIn('freeze-not-frozen', {c for c, _ in freeze_2x2.check(root, require_frozen=True,
                                                                          items=False)['problems']})

    def test_each_omission_is_refused_with_its_code(self):  # mutation tests, one per element
        for code, phrase in OMISSIONS:
            with self.subTest(code=code, phrase=phrase):
                self.assertIn(phrase, DRAFT_2X2)
                self.assertIn(code, codes(DRAFT_2X2.replace(phrase, '')))

    def test_block_omissions_are_refused(self):
        factorial = '"fallback": ["description-only", "use-case-first/absent"],'
        self.assertIn('freeze-fallback', codes(DRAFT_2X2.replace(factorial, '"fallback": null,')))
        self.assertIn('freeze-futility', codes(DRAFT_2X2.replace('"floor": 0.5,', '"floor": 0.4,')))
        self.assertIn('freeze-seeded-blocks', codes(DRAFT_2X2.replace('"scheduleSeed": 91011,', '"scheduleSeed": null,')))

    def test_sc046_a_missing_or_placeholder_decisive_cell_is_refused(self):  # REQ-044
        null_cell = PLACEHOLDER_2X2.replace('"decisiveCell": "DECISIVE-CELL-D1"', '"decisiveCell": null')
        self.assertIn('freeze-decisive-cell', codes(null_cell))  # refused even in a draft
        self.assertIn('freeze-decisive-cell', codes(PLACEHOLDER_2X2, frozen=True))  # the placeholder at the freeze
        self.assertIn('freeze-decisive-cell', codes(PLACEHOLDER_2X2.replace('"DECISIVE-CELL-D1"', '"current/absent"')))
        self.assertNotIn('freeze-decisive-cell', codes(DRAFT_2X2, frozen=True))  # the decided cell is accepted

    def test_the_analysis_must_be_a_shipped_t007_analysis(self):  # REQ-018: in lightning_gate_b.ANALYSES
        self.assertIn('freeze-analysis', codes(PLACEHOLDER_2X2, frozen=True))  # the placeholder at the freeze
        self.assertIn('freeze-analysis', codes(PLACEHOLDER_2X2.replace('"ANALYSIS-D2"', '"logistic-mixed"')))
        self.assertNotIn('freeze-analysis', codes(DRAFT_2X2))  # exact-mcnemar, owner decision D2

    def test_decided_text_has_no_open_decision(self):
        problems, open_decisions = freeze_2x2.check_text(DRAFT_2X2, frozen=False)
        self.assertEqual((problems, open_decisions), ([], []))
        # frozen, the draft status line and an unpinned block are still refused
        self.assertTrue({'freeze-not-frozen', 'freeze-factorial-block'} <= codes(DRAFT_2X2, frozen=True))

    def test_the_cli_check_exit_codes(self):
        # the committed protocol is frozen (2026-12-03) and passes the strict check
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(freeze_2x2.main(['--check', '--require-frozen']), 0)
        self.assertIn(': frozen;', out.getvalue())
        self.assertIn('owner decisions open: none', out.getvalue())
        # the decided draft passes the draft check and fails the strict one
        root = self.write_root(DRAFT_2X2)
        with patch.object(freeze_2x2, 'ROOT', root), patch.object(freeze_2x2, 'check_items', lambda r: ([], [])):
            with contextlib.redirect_stdout(io.StringIO()) as out:
                self.assertEqual(freeze_2x2.main(['--check']), 0)
            self.assertIn('not frozen', out.getvalue())
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()) as err:
                self.assertEqual(freeze_2x2.main(['--check', '--require-frozen']), 1)
        self.assertIn('freeze-not-frozen', err.getvalue())
        # the open decisions are reported on a placeholder protocol, which still passes the draft check
        root = self.write_root(PLACEHOLDER_2X2)
        with patch.object(freeze_2x2, 'ROOT', root), patch.object(freeze_2x2, 'check_items', lambda r: ([], [])), \
                contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(freeze_2x2.main(['--check']), 0)
        self.assertIn('owner decisions open: D1, D2', out.getvalue())


class FutilityStopTests(unittest.TestCase):
    """SC-057: after a recorded REQ-046 stop, the shared run gate refuses each selection and held-out task."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def write(self, outcome):
        path = self.root / gate_b.FACTORIAL_REPORT
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({'futility': {'outcome': outcome}}), 'utf-8')

    def gate_code(self, task):
        with self.assertRaises(runner.RunnerError) as caught:
            runner.check_run_gate(self.root, runner.RunGate('SPEC-091', task, 'missing/FREEZE.json'), 'r')
        return caught.exception.code

    def assert_stopped(self, task):
        self.write('stop')
        self.assertEqual(self.gate_code(task), 'futility-stop')

    def test_t013_is_refused_after_a_stop(self):
        self.assert_stopped('T013')

    def test_t019_is_refused_after_a_stop(self):
        self.assert_stopped('T019')

    def test_t014_is_refused_after_a_stop(self):
        self.assert_stopped('T014')

    def test_t023_is_refused_after_a_stop(self):
        self.assert_stopped('T023')

    def test_t021_is_refused_after_a_stop(self):
        self.assert_stopped('T021')

    def test_t015_is_refused_after_a_stop(self):
        self.assert_stopped('T015')

    def test_allowed_tasks_and_outcomes_pass_the_rule(self):  # then fail later, at the missing freeze
        self.write('stop')
        for task in ('T016', 'T017', 'T012'):  # the OD-12 documentation, T016 and T017 stay allowed
            self.assertEqual(self.gate_code(task), 'protocol-not-frozen')
        for outcome in ('continue', 'no-outcome'):
            self.write(outcome)
            self.assertEqual(self.gate_code('T013'), 'protocol-not-frozen')

    def test_an_absent_report_before_and_after_the_2x2_freeze(self):
        # before the T011 freeze no rule reading can exist: allowed (documented in check_not_stopped)
        self.assertEqual(self.gate_code('T014'), 'protocol-not-frozen')
        freeze = self.root / gate_b.FACTORIAL_FREEZE
        freeze.parent.mkdir(parents=True, exist_ok=True)
        freeze.write_text('{}', 'utf-8')
        for task in gate_b.STOPPED_TASKS:  # frozen, report absent: the outcome is unknown
            with self.subTest(task=task):
                self.assertEqual(self.gate_code(task), 'futility-unknown')
        self.assertEqual(self.gate_code('T017'), 'protocol-not-frozen')

    def test_an_unreadable_record_refuses(self):
        (self.root / gate_b.FACTORIAL_REPORT).parent.mkdir(parents=True)
        (self.root / gate_b.FACTORIAL_REPORT).write_text('{}', 'utf-8')
        self.assertEqual(self.gate_code('T014'), 'futility-record-invalid')


class ClaudeOnlyBuildTests(unittest.TestCase):
    """REQ-025: the 2x2 cells come from a Claude Code-only package of the pinned commit (no host started)."""

    def fake_run(self, source_commit):
        calls = []

        def run(command, **kwargs):
            calls.append(command)
            if '-c' in command:  # the pinned build script
                record = {'arm': 'final', 'sourceCommit': source_commit}
                return subprocess.CompletedProcess(command, 0, json.dumps({'plugin': '/x', 'record': record}), '')
            return subprocess.CompletedProcess(command, 0, b'', b'')
        return run, calls

    def test_claude_only_selects_the_claude_build_and_a_commit_mismatch_refuses(self):
        for claude_only, script in ((True, runner._PINNED_CLAUDE_BUILD), (False, runner._PINNED_BUILD)):
            run, calls = self.fake_run('f' * 40)
            with self.subTest(claude_only=claude_only), tempfile.TemporaryDirectory() as tmp, \
                    patch.object(runner.subprocess, 'run', run), self.assertRaises(runner.RunnerError) as caught:
                runner.build_pinned_plugin('e' * 40, Path(tmp), Path(tmp) / 'cache', claude_only=claude_only)
            self.assertEqual(caught.exception.code, 'protocol-hash-mismatch')
            builds = [c for c in calls if '-c' in c]
            self.assertEqual([c[c.index('-c') + 1] for c in builds], [script])
        self.assertIn('include_opencode=False', runner._PINNED_CLAUDE_BUILD)
        self.assertNotIn("'hosts'", runner._PINNED_CLAUDE_BUILD)  # hosts come from the package files

    def test_the_2x2_cells_use_the_claude_only_build(self):
        from scripts import spec091_factorial_run as factorial_run
        seen = {}

        def build(commit, work, cache, **kwargs):
            seen.update(kwargs)
            raise runner.RunnerError('stop here', 'source-unavailable')
        with tempfile.TemporaryDirectory() as tmp, patch.object(runner, 'build_pinned_plugin', build), \
                self.assertRaises(runner.RunnerError):
            factorial_run.build_arms('e' * 40, 'claude-sonnet-5-5', Path(tmp))
        self.assertEqual(seen, {'claude_only': True})


if __name__ == '__main__':
    unittest.main()
