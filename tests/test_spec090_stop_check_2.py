# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-090 T024 v2: the corrected A/A check of the stop lever. The rule, its exact calibration and power, the
replayed stop on unstopped rollouts, the fresh prompt set and its leakage rule, the freeze and a fake-host rehearsal."""
from __future__ import annotations

import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path

from agent_braid import lightning_hosts as hosts
from agent_braid import lightning_runner as runner
from agent_braid import lightning_store as store_mod
from scripts import spec090_build_stop_check as build
from scripts import spec090_pilot as pilot
from scripts import spec090_pilot_run as pilot_run
from scripts import spec090_stop_check_2 as check
from tests.test_lightning_stop import _rows, _stream

ROOT = pilot.ROOT
CUT_OK = {'fired': True, 'firstAttemptEqual': True, 'validEqual': True}


def _row(full_valid: bool, stop_valid: bool, *, full_call: bool = True, stop_call: bool = True,
         cut: dict | None = CUT_OK, stopped: bool | None = None) -> dict:
    return {'full': {'valid': full_valid, 'firstAttempt': full_call, 'stopped': False, 'cut': cut if full_call else None},
            'stop': {'valid': stop_valid, 'firstAttempt': stop_call,
                     'stopped': stop_call if stopped is None else stopped}}


def _rows40(discordant_full: int = 2, discordant_stop: int = 3) -> list[dict]:
    """``check.PAIRS`` rows: 60 % valid in both arms, the given discordant pairs (run 1's rate is about 0.10)."""
    rows = [_row(True, False)] * discordant_full + [_row(False, True)] * discordant_stop
    concordant_valid = check.PAIRS * 6 // 10 - len(rows)
    return rows + [_row(True, True)] * concordant_valid + [_row(False, False)] * (check.PAIRS - len(rows)
                                                                                     - concordant_valid)


class RuleTests(unittest.TestCase):
    def test_frozen_critical_value_is_the_exact_calibration(self):
        self.assertEqual(check.calibrated_critical(check.PAIRS, check.MARGIN, check.ALPHA), check.CRITICAL)
        self.assertLessEqual(check.worst_size(check.PAIRS, check.MARGIN, check.CRITICAL), check.ALPHA)

    def test_power_at_the_first_runs_discordance(self):
        power = check.power_table()
        self.assertGreaterEqual(power['0.10'], 0.90)  # run 1: 2 discordant of 20 pairs
        self.assertGreaterEqual(power['0.15'], 0.90)
        self.assertEqual(check.PAIRS, 100)

    def test_interval_and_equivalence(self):
        low, high = check.interval(5, 5, 100)
        self.assertAlmostEqual(low, -high)
        self.assertTrue(check.equivalent(5, 5, 100))
        self.assertFalse(check.equivalent(12, 0, 100))  # a gross drop in the stop arm
        self.assertFalse(check.equivalent(0, 12, 100))
        self.assertFalse(check.equivalent(0, 0, 3))    # too few pairs to show anything

    def test_first_run_outcome_would_pass_v2_on_the_primary(self):
        """Run 1's outcome (equal rates, discordance about 0.10) at 100 pairs is equivalent; presence mismatches do
        not fail."""
        rows = _rows40()
        rows[-1] = _row(False, False, full_call=True, stop_call=False)   # the stop arm made no call: invalid only
        rows[-2] = _row(False, False, full_call=False, stop_call=True)
        value = check.decide(rows, complete=True)
        self.assertTrue(value['passed'], value['checks'])

    def test_each_check_fails_on_its_own(self):
        cases = {
            'complete': (_rows40(), False),
            'equivalent': (_rows40(discordant_full=15, discordant_stop=0), True),
            'stoppedAfterRecordedAttempt': ([*_rows40()[:-1], _row(False, False, stop_call=False, stopped=True)], True),
            'stopEffective': ([*_rows40()[:-1], _row(True, True, stopped=False)], True),
        }
        for name, (rows, complete) in cases.items():
            with self.subTest(name):
                value = check.decide(rows, complete=complete)
                self.assertFalse(value['passed'])
                self.assertEqual([k for k, v in value['checks'].items() if not v], [name])
        for cut in (None, dict(CUT_OK, fired=False), dict(CUT_OK, firstAttemptEqual=False),
                    dict(CUT_OK, validEqual=False)):
            with self.subTest(cut=cut):
                value = check.decide([*_rows40()[:-1], _row(True, True, cut=cut)], complete=True)
                self.assertEqual([k for k, v in value['checks'].items() if not v], ['fullArmCutUnchanged'])

    def test_no_stop_at_all_fails(self):
        rows = [dict(r, stop=dict(r['stop'], stopped=False)) for r in _rows40()]
        self.assertFalse(check.decide(rows, complete=True)['checks']['stopEffective'])

    def test_a_short_row_list_is_incomplete(self):
        self.assertFalse(check.decide(_rows40()[:-1], complete=True)['checks']['complete'])


class CutTests(unittest.TestCase):
    def test_the_cut_is_the_stopped_prefix(self):
        rows = _rows()
        prefix, fired = hosts.first_attempt_cut(_stream(rows))
        self.assertTrue(fired)
        self.assertEqual(prefix, _stream(rows[:6]))

    def test_without_an_analyze_work_result_the_whole_stream_is_kept(self):
        rows = _rows()[:5]
        self.assertEqual(hosts.first_attempt_cut(_stream(rows)), (_stream(rows), False))

    def _facts(self, stdout: str, valid: bool):
        from types import SimpleNamespace
        from unittest import mock
        lab = SimpleNamespace(secrets=SimpleNamespace(redact_json=lambda v: v), config={'reward': {'components': {}}},
                              scoring=None, scoring_sha=None)
        host = SimpleNamespace(name='claude-code', lab=None)

        def compute(rollout_id, case, attempts, *, canary_hits, **_):
            return {'d4FirstAttempt': bool(attempts) and canary_hits == 0}
        with mock.patch.object(runner.reward_mod, 'compute', compute), \
                mock.patch.object(runner.reward_mod, 'scoring_attempts', lambda parsed: parsed):
            parsed = runner.reward_mod.parsed_attempts(hosts.attempts_from(hosts.parse_claude(stdout), 'claude-code'))
            return runner._first_attempt_cut_facts(lab, host, {'id': 'x'}, 'r', stdout, parsed, valid)

    def test_replay_scores_the_prefix_like_a_stopped_rollout(self):
        rows = _rows()
        self.assertEqual(self._facts(_stream(rows), True), CUT_OK)
        # A canary after the scored call makes the full rollout invalid; the stopped prefix would be valid.
        late = [*rows[:6], {'type': 'assistant', 'message': {'id': 'c', 'model': 'm', 'content': [
            {'type': 'text', 'text': runner.LIGHTNING_CANARY}]}}, *rows[6:]]
        self.assertEqual(self._facts(_stream(late), False), dict(CUT_OK, validEqual=False))

    def test_a_failing_replay_is_a_missing_record(self):
        from types import SimpleNamespace
        lab = SimpleNamespace(secrets=SimpleNamespace(redact_json=lambda v: 1 / 0))
        host = SimpleNamespace(name='claude-code', lab=None)
        self.assertIsNone(runner._first_attempt_cut_facts(lab, host, {}, 'r', _stream(_rows()), [], True))

    def test_store_validates_the_cut_record(self):
        good = {'schema': store_mod.META_SCHEMA, 'runId': 'r', 'rolloutId': 'x', 'attemptId': 'a',
                'configDigest': '0' * 64, 'toolCallCount': 0, 'skillInvoked': False, 'protocolSha256': None,
                **{k: None for k in store_mod.META_TEXT}}
        store_mod._meta_entry(dict(good, firstAttemptCut=CUT_OK))
        for bad in ({'fired': True}, dict(CUT_OK, fired=1), 'yes'):
            with self.subTest(bad=bad), self.assertRaises(KeyError):
                store_mod._meta_entry(dict(good, firstAttemptCut=bad))

    def test_lab_arms_audit_only_the_full_arm(self):
        arms = check.lab_arms(Path('/x'), '0' * 64)
        self.assertTrue(arms['full'].audit_first_attempt_cut and not arms['full'].stop_after_first_attempt)
        self.assertTrue(arms['stop'].stop_after_first_attempt and not arms['stop'].audit_first_attempt_cut)


class PromptSetTests(unittest.TestCase):
    def test_the_set_is_fresh_and_clean(self):
        summary = build.check(ROOT)
        self.assertEqual(summary['items'], 100)
        self.assertEqual(summary['classPlan'], build.CLASS_PLAN)

    def test_a_copied_window_is_refused(self):
        from scripts import spec090_freeze as freeze
        corpus = freeze.load_corpus(ROOT, exclude=(build.PROMPTS,))
        borrowed = pilot.load_prompts(ROOT)['cases'][0]['prompt']
        with self.assertRaises(freeze.FreezeError) as caught:
            freeze.check_leakage('SC2-99', 'Agent Braid, hello. ' + borrowed, corpus)
        self.assertIn(caught.exception.code, ('leak-window', 'leak-fingerprint'))

    def test_the_freeze_files_are_not_prompt_sets(self):
        from scripts import spec090_freeze as freeze
        self.assertIn(check.FREEZE, freeze.NOT_PROMPT_SETS)
        self.assertIn(build.PROMPTS, freeze.slice_files(ROOT))


class FreezeTests(unittest.TestCase):
    def test_freeze_writes_once_and_load_checks_the_rule(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            shutil.copytree(ROOT / 'specs', root / 'specs')
            for path in (*check.CODE, pilot.SKILL):
                (root / path).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy(ROOT / path, root / path)
            (root / check.FREEZE).unlink(missing_ok=True)  # after the freeze PR the committed files are frozen
            (root / check.PROTOCOL).write_text(f'# T024 v2\n\n{check.STATUS_DRAFT} Draft.\n\nBody.\n\n'
                                               f'{check.FROZEN_HEADING}\n', encoding='utf-8')
            # the skill arms.json was derived from; the canonical file may have changed since (SPEC-079 amendment
            # of 2026-12-24), and the frozen arms do not follow it
            skill = (ROOT / 'tests/fixtures/spec079/analyze-skill-20261129.txt').read_bytes()
            self.assertEqual(pilot.arms_record(skill), pilot.check_arms(ROOT))
            record = check.freeze(root, plugin_commit='a' * 40, skill_at_commit=skill,
                                  host_cli_version='2.1.311 (Claude Code)', model='claude-sonnet-5-5')
            self.assertEqual(record['stopCheck']['rule']['critical'], check.CRITICAL)
            self.assertEqual(record['protocolSha256'], pilot_run.sha256_file(root / check.PROTOCOL))
            self.assertEqual(check.load_freeze(root)['protocolSha256'], record['protocolSha256'])
            self.assertEqual(check.expected_rollouts(root, record), 220)
            with self.assertRaises(pilot.PilotError) as caught:
                check.freeze(root, plugin_commit='a' * 40, skill_at_commit=skill, host_cli_version='v', model='m')
            self.assertEqual(caught.exception.code, 'stop-check-already-frozen')

    def test_run_refuses_another_run_id_and_without_a_gate(self):
        with self.assertRaises(pilot.PilotError):
            check.run(None, 'spec090-stop-check-1')
        with tempfile.TemporaryDirectory() as tmp, self.assertRaises((pilot.PilotError, runner.RunnerError)):
            check.run(Path(tmp), check.RUN_ID)


class RehearsalTests(unittest.TestCase):
    def test_full_rehearsal_on_fake_hosts_passes(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(os.path.realpath(tmp)) / 'home'
            home.mkdir(mode=0o700)
            environ = {k: v for k, v in os.environ.items() if k not in ('ANTHROPIC_API_KEY', 'ANTHROPIC_BASE_URL')}
            status = check.rehearse(home, 'rehearsal-v2', environ=environ)
            self.assertIsNone(status['refusal'])
            self.assertTrue(status['arms']['full']['auditFirstAttemptCut'])
            label = next(iter(store_mod.RunStore(home, 'rehearsal-v2').read('result'))).value['label']
            record = {'protocolSha256': None, 'drift': check.drift_value(host_cli_version=pilot_run.FAKE_PINS[0],
                                                                        model=pilot_run.FAKE_PINS[1])}
            value = check.report(home, 'rehearsal-v2', record=record, label=label)
            self.assertTrue(value['passed'], value['checks'])
            self.assertEqual(value['validFirstAttempt']['pairs'], 100)
            self.assertEqual(value['stoppedRollouts'], 100)
            self.assertEqual(value['fullArmCutAudited'], 100)
            json.dumps(value)


if __name__ == '__main__':
    unittest.main()
