# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-090 T023 static Gate 0 (SC-052) and the T022 prerequisites: the gate A twin and split are governed prompt
sets and the split is held-out. Zero rollouts. Kept apart from tests/test_lightning_gate_a.py, whose bytes are
hashed as obtained evidence in the SPEC-090 assurance record."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from agent_braid import lightning_gate_a as gate_a
from agent_braid import lightning_runner as runner
from scripts import spec090_static_gate0 as static
from tests.test_lightning_gate_a import DRIFT_PROTOCOL, ROOT, code_of

# --- static Gate 0 (T023, SC-052) and the gate A prompt sets (T022 prerequisites) --------------------------------

GATE_A_FREEZE = json.loads((ROOT / static.GATE_A_FREEZE).read_text())
FROZEN = gate_a.GateAProtocol.parse(GATE_A_FREEZE['gateA'])
SPLIT_CASES = json.loads((ROOT / GATE_A_FREEZE['prompts']['split']['path']).read_text())['cases']


def always(value):
    return lambda case, kind, request: value


def rounded(value):
    if isinstance(value, float):
        return round(value, 12)
    if isinstance(value, dict):
        return {k: rounded(v) for k, v in value.items()}
    if isinstance(value, list):
        return [rounded(v) for v in value]
    return value


class Gate0Tests(unittest.TestCase):
    def test_static_gate0(self):  # SC-052: the frozen split, the real analyze-work service, zero rollouts
        report = static.run_static_gate0(ROOT)
        self.assertTrue(report['passed'])
        self.assertEqual((report['rollouts'], report['prompts'], report['referenceFailures']), (0, 100, []))
        self.assertEqual(set(report['nulls']), {c['class'] for c in SPLIT_CASES})
        for cls, entry in report['nulls'].items():
            self.assertEqual(entry['null'], static.CLASS_NULLS[cls])
            self.assertEqual(entry['unexpectedPasses'], [])
            self.assertTrue(entry['missesGate'])
        self.assertEqual(report['splitSha256'], GATE_A_FREEZE['prompts']['split']['sha256'])

    def test_the_recorded_report_is_the_frozen_split_report(self):
        self.maxDiff = None
        recorded = json.loads((ROOT / static.STATIC_REPORT).read_text())
        fresh = json.loads(json.dumps(static.run_static_gate0(ROOT)))
        self.assertEqual(rounded(recorded), rounded(fresh))  # libm may differ in the last float digit

    def test_a_failing_reference_fails_static_gate0(self):
        report = static.static_gate0(FROZEN, SPLIT_CASES, always(False))
        self.assertFalse(report['passed'])
        self.assertEqual(len(report['referenceFailures']), 100)

    def test_a_null_that_passes_its_class_fails_static_gate0(self):
        report = static.static_gate0(FROZEN, SPLIT_CASES, always(True))  # every request valid, nulls included
        self.assertFalse(report['passed'])
        self.assertEqual(report['referenceFailures'], [])
        self.assertTrue(all(e['unexpectedPasses'] for c, e in report['nulls'].items() if e['null'] != 'no-call'))

    def test_a_split_prompt_without_a_reference_is_refused(self):
        cases = [dict(SPLIT_CASES[0], expect=None) if i == 0 else c for i, c in enumerate(SPLIT_CASES)]
        del cases[0]['expect']
        self.assertEqual(code_of(self, static.static_gate0, FROZEN, cases, always(True)), 'static-reference-missing')

    def test_a_split_of_another_size_or_class_is_refused(self):
        self.assertEqual(code_of(self, static.static_gate0, FROZEN, SPLIT_CASES[:99], always(True)),
                         'split-size-mismatch')
        cases = [dict(SPLIT_CASES[0], **{'class': 'new-class'}), *SPLIT_CASES[1:]]
        self.assertEqual(code_of(self, static.static_gate0, FROZEN, cases, always(True)), 'static-null-missing')


class GateAPromptSetTests(unittest.TestCase):
    """SPEC-090 T022 prerequisites: the gate A twin and split are governed, and the split is held-out."""

    def setUp(self):
        self.home = Path(tempfile.mkdtemp())
        self.addCleanup(__import__('shutil').rmtree, self.home, True)

    def session(self, prompt_set, prompt_file, gate, **kwargs):
        from scripts import spec090_pilot_run as pilot_run
        cases = json.loads((ROOT / prompt_file).read_text())['cases']
        arm = runner.LabArm(self.home / 'plugin', '0' * 64)
        with patch('subprocess.Popen', side_effect=AssertionError('launched')), \
                self.assertRaises(runner.RunnerError) as caught:
            runner.run_lab_session(self.home, 'gate-a-test', gate, arms={'shipped': arm}, prompt_file=prompt_file,
                                   blocks=[(cases[0]['id'], 1)], prompt_set=prompt_set,
                                   config=pilot_run.lab_config(), model=None, **kwargs)
        self.assertFalse((self.home / 'lightning').exists())  # refused before any store or rollout
        return caught.exception.code

    def gated(self, task):
        return patch.multiple(runner, check_run_gate=lambda root, gate, run_id: {'task': gate.task},
                              load_drift=lambda root, gate: DRIFT_PROTOCOL), \
            runner.RunGate('SPEC-090', task, static.GATE_A_FREEZE)

    def test_both_sets_are_governed_by_spec090(self):
        for name, (path, _) in runner.GATE_A_SETS.items():
            self.assertEqual(runner.GOVERNED[name], 'SPEC-090')
            self.assertEqual(GATE_A_FREEZE['prompts'][name.rsplit('-', 1)[1]]['path'], path)

    def test_a_real_session_without_a_gate_is_refused(self):
        for name, (path, _) in runner.GATE_A_SETS.items():
            self.assertEqual(self.session(name, path, None), 'owner-yes-missing')

    def test_a_real_run_without_a_gate_is_refused(self):
        from scripts import spec090_pilot_run as pilot_run
        for name in runner.GATE_A_SETS:
            with patch('subprocess.Popen', side_effect=AssertionError('launched')), \
                    self.assertRaises(runner.RunnerError) as caught:
                runner.run(self.home, pilot_run.lab_config(), prompt_set=name, run_id='gate-a-test')
            self.assertEqual(caught.exception.code, 'owner-yes-missing')

    def test_a_gate_of_another_specification_is_refused(self):
        patched, _ = self.gated('T022')
        with patched:
            code = self.session('spec090-gate-a-twin', runner.GATE_A_SETS['spec090-gate-a-twin'][0],
                                runner.RunGate('SPEC-091', 'T007', static.GATE_A_FREEZE))
        self.assertEqual(code, 'owner-yes-missing')

    def test_the_split_runs_under_t017_only_and_the_twin_under_t022_only(self):
        split, twin = (runner.GATE_A_SETS[n][0] for n in ('spec090-gate-a-split', 'spec090-gate-a-twin'))
        patched, gate = self.gated('T022')
        with patched:
            self.assertEqual(self.session('spec090-gate-a-split', split, gate), 'owner-yes-missing')
        patched, gate = self.gated('T017')
        with patched:
            self.assertEqual(self.session('spec090-gate-a-twin', twin, gate), 'owner-yes-missing')

    def test_a_governed_file_keeps_its_prompt_set_name(self):
        split, twin = (runner.GATE_A_SETS[n][0] for n in ('spec090-gate-a-split', 'spec090-gate-a-twin'))
        patched, gate = self.gated('T017')
        with patched:
            self.assertEqual(self.session('spec090-gate-a-pilot', split, gate), 'config-enum')  # would drop the canary
            self.assertEqual(self.session('spec090-gate-a-split', twin, gate), 'config-enum')
        for path in (split, f'{runner.GATE_A_DIR}/reserve.json', f'{runner.GATE_A_DIR}/pool.json'):
            self.assertEqual(self.session('development', path, None, fake_hosts=True,
                                          drift=DRIFT_PROTOCOL), 'config-enum')

    def test_the_split_is_held_out(self):
        self.assertIn(runner.HOLDOUT_CANARY, runner.canary_note('spec090-gate-a-split'))
        self.assertNotIn(runner.HOLDOUT_CANARY, runner.canary_note('spec090-gate-a-twin'))
        for name in ('split', 'reserve', 'pool'):
            self.assertIn(f'{runner.GATE_A_DIR}/{name}.json', runner.OPTIMIZER_DENIED)
        self.assertNotIn(f'{runner.GATE_A_DIR}/twin.json', runner.OPTIMIZER_DENIED)

    def test_every_gate_a_set_is_a_result_prompt_set(self):
        from agent_braid import lightning_schema as schema
        for name in runner.GATE_A_SETS:
            self.assertIn(name, schema.PROMPT_SETS)


if __name__ == '__main__':
    unittest.main()
