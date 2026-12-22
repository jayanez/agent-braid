# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-090 T016: the gate A pool, its seeded partition, leakage and protocol checks (SC-029, SC-050, SC-051, SC-054),
with zero rollouts."""
from __future__ import annotations

import json
import unittest
from unittest import mock

from scripts import spec090_build_gate_a as gate_build
from scripts import spec090_freeze as freeze
from scripts import spec090_gate_a_run as gate_run
from scripts import spec090_pilot as pilot

ROOT = gate_build.ROOT


class PartitionTests(unittest.TestCase):
    def test_sc050_partition_is_reproducible_disjoint_and_covers_the_pool(self):
        pool = gate_build.build_pool()
        first, second = gate_build.partition(pool), gate_build.partition(pool)
        self.assertEqual(first, second)
        ids = [c['id'] for part in first.values() for c in part]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(set(ids), {c['id'] for c in pool['cases']})
        self.assertEqual({k: len(v) for k, v in first.items()}, gate_build.SIZES)
        self.assertNotEqual(gate_build.partition(pool, seed=1), first)

    def test_committed_files_are_the_fresh_seeded_build(self):
        data = gate_build.build()
        for name, path in gate_build.paths().items():
            self.assertEqual((ROOT / path).read_text('utf-8'), gate_build.render(data[name]), path)


class RefusalTests(unittest.TestCase):
    def test_sc051_an_item_without_the_product_is_rejected_by_name(self):
        intro = {k: [t.replace('Agent Braid', 'the tool') for t in v] for k, v in gate_build.INTRO.items()}
        with mock.patch.dict(gate_build.INTRO, intro):
            with self.assertRaises(pilot.PilotError) as caught:
                gate_build.build_pool()
        self.assertEqual(caught.exception.code, 'gate-a-product')
        self.assertIn('GA-001', str(caught.exception))

    def test_sc029_windows_shared_with_v4_or_the_audit_set_are_refused(self):
        corpus = freeze.load_corpus(exclude=freeze.GATE_A_FILES)
        audit = json.loads((ROOT / freeze.AUDIT).read_text('utf-8'))['cases'][0]['prompt']
        v4 = next(e for e in corpus.entries if e.family == 'v4').prompt
        for text in (audit, 'Agent Braid please ' + ' '.join(v4.split()[:12])):
            with self.assertRaises(freeze.FreezeError) as caught:
                freeze.check_leakage('GA-999', text, corpus)
            self.assertTrue(caught.exception.code.startswith('leak-'))

    def test_sc054_a_protocol_stating_the_zero_rule_is_refused(self):
        for text in ('Gate condition: no prompt is 0/3.', 'no prompt may be zero out of three', 'No Prompt at 0 / 3'):
            with self.assertRaises(freeze.FreezeError) as caught:
                freeze.check_protocol_text(text)
            self.assertEqual(caught.exception.code, 'protocol-zero-rule')
        freeze.check_protocol_text('The earlier rule "no prompt is 0/3" MUST NOT be used.')
        freeze.check_protocol_text((ROOT / freeze.PROTOCOL).read_text('utf-8'))

    def test_gate_a_block_parses_with_the_tripwire_threshold(self):
        block = freeze.gate_a_block(ROOT)
        trip = block['tripwire']
        self.assertEqual((trip['shippedArmInvocationRate'], trip['margin'], trip['twinSize']), (0.95, 0.10, 20))
        self.assertEqual((block['splitSize'], block['reserveSize'], block['replacementCap']), (100, 5, 3))


class StopRuleTests(unittest.TestCase):
    def test_stop_applies_only_to_a_passing_report_of_the_frozen_t024_protocol(self):
        record = {'arm': {'stopAfterFirstAttempt': {'rule': 'if-t024-passed', 'report': gate_run.STOP_REPORT,
                                                't024ProtocolSha256': 'a' * 64}}}
        cases = [(1, b''), (0, b'not json'), (0, json.dumps({'task': 'T024', 'passed': False,
                                                              'protocolSha256': 'a' * 64}).encode()),
                 (0, json.dumps({'task': 'T024', 'passed': True, 'protocolSha256': 'b' * 64}).encode())]
        for code, out in cases:
            with mock.patch.object(gate_run.pilot_run, 'git', return_value=mock.Mock(returncode=code, stdout=out)):
                self.assertFalse(gate_run.stop_applies(ROOT, record))
        good = json.dumps({'task': 'T024', 'passed': True, 'protocolSha256': 'a' * 64}).encode()
        with mock.patch.object(gate_run.pilot_run, 'git', return_value=mock.Mock(returncode=0, stdout=good)):
            self.assertTrue(gate_run.stop_applies(ROOT, record))



class StopRuleV2Tests(unittest.TestCase):
    """The rule after the T016 re-freeze names the T024 v2 report and protocol; a failing, run-1 or unknown report is
    refused."""
    V2 = '1643291059a2b8e0b9fd5536f4591e217966afc4c2cc3aa4f9635543296859f8'

    def _applies(self, rule, report):
        out = json.dumps(report).encode() if isinstance(report, dict) else report
        with mock.patch.object(gate_run.pilot_run, 'git', return_value=mock.Mock(returncode=0, stdout=out)) as git:
            value = gate_run.stop_applies(ROOT, {'arm': {'stopAfterFirstAttempt': rule}})
        return value, git

    def test_the_committed_v2_report_turns_the_lever_on_under_the_v2_rule(self):
        rule = {'rule': 'if-t024-passed', 'report': freeze.STOP_REPORT_2, 't024ProtocolSha256': self.V2}
        report = (ROOT / freeze.STOP_REPORT_2).read_bytes()
        value, git = self._applies(rule, report)
        self.assertTrue(value)
        git.assert_called_once_with(ROOT, 'show', f'origin/develop:{freeze.STOP_REPORT_2}')

    def test_a_failing_mismatched_or_foreign_report_is_refused(self):
        rule = {'rule': 'if-t024-passed', 'report': freeze.STOP_REPORT_2, 't024ProtocolSha256': self.V2}
        run1 = json.loads((ROOT / freeze.STOP_REPORT).read_bytes())
        self.assertFalse(run1['passed'])
        for report in (dict(run1, protocolSha256=self.V2), run1,
                       {'task': 'T024', 'passed': True, 'protocolSha256': run1['protocolSha256']},
                       {'task': 'T022', 'passed': True, 'protocolSha256': self.V2},
                       {'task': 'T024', 'passed': 'true', 'protocolSha256': self.V2}, b'[]'):
            self.assertFalse(self._applies(rule, report)[0], report)
        good = {'task': 'T024', 'passed': True, 'protocolSha256': self.V2}
        for bad_rule in (dict(rule, report='specs/x.json'), dict(rule, rule='always')):
            self.assertFalse(self._applies(bad_rule, good)[0], bad_rule)


class RefreezeTests(unittest.TestCase):
    """T016 re-freeze (owner option B): only the stop rule changes; everything else is byte-identical."""

    def _tree(self, tmp):
        import shutil
        from pathlib import Path
        root = Path(tmp)
        shutil.copytree(ROOT / pilot.SPEC, root / pilot.SPEC)
        self._undo(root)
        return root

    @staticmethod
    def _undo(root):
        """Turn the committed (re-frozen) tree back into the run-1 freeze the re-freeze starts from."""
        gate = json.loads((root / freeze.GATE_FREEZE).read_text())
        record = freeze.load_record(root)
        entry = record['entries']['gateA']
        if 'supersedes' not in entry:
            return
        run1 = json.loads((root / freeze.STOP_CHECK_FREEZE).read_text())['protocolSha256']
        v2 = gate['arm']['stopAfterFirstAttempt']['t024ProtocolSha256']
        text = (root / freeze.PROTOCOL).read_text()
        lines = [line for line in text.splitlines() if not line.startswith(freeze.REFREEZE_HEADING)]
        text = '\n'.join(lines) + '\n'
        text = text.replace('`evidence/stop-check-2.json` on `develop`', '`evidence/stop-check.json` on `develop`', 1)
        text = text.replace(f'protocol `{v2}` passed', f'protocol `{run1}` passed', 1)
        (root / freeze.PROTOCOL).write_text(text)
        old = entry['supersedes'][-1]
        gate['arm']['stopAfterFirstAttempt'] = {'rule': 'if-t024-passed', 'report': freeze.STOP_REPORT,
                                                't024ProtocolSha256': run1}
        gate['protocolSha256'] = old['protocolSha256']
        (root / freeze.GATE_FREEZE).write_text(pilot.dump(gate))
        restored = {k: v for k, v in entry.items() if k not in ('supersedes', 'stopReportCommit')}
        restored.update(old)
        record['entries']['gateA'] = restored
        (root / freeze.FREEZE).write_text(pilot.dump(record))
        assert freeze.check_gate_a_frozen(root, require_frozen=True)['protocolSha256'] == old['protocolSha256']

    def test_the_re_freeze_reproduces_the_committed_files(self):
        import tempfile
        if 'supersedes' not in freeze.load_record(ROOT)['entries']['gateA']:
            self.skipTest('gate A not re-frozen in this checkout')
        commit = freeze.load_record(ROOT)['entries']['gateA']['stopReportCommit']
        with tempfile.TemporaryDirectory() as tmp:
            root = self._tree(tmp)
            with mock.patch.object(freeze, 'on_develop', return_value=commit), \
                    mock.patch.object(freeze.pilot_run, 'git', return_value=self._report()):
                freeze.refreeze_gate_a_stop(root)
            for path in (freeze.PROTOCOL, freeze.GATE_FREEZE, freeze.FREEZE):
                self.assertEqual((root / path).read_bytes(), (ROOT / path).read_bytes(), path)

    def _report(self, **change):
        value = json.loads((ROOT / freeze.STOP_REPORT_2).read_bytes())
        value.update(change)
        return mock.Mock(returncode=0, stdout=json.dumps(value).encode())

    def _refreeze(self, root, report):
        with mock.patch.object(freeze, 'on_develop', return_value='c' * 40), \
                mock.patch.object(freeze.pilot_run, 'git', return_value=report):
            return freeze.refreeze_gate_a_stop(root)

    def test_only_the_stop_rule_and_its_hashes_change(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            root = self._tree(tmp)
            before_gate = json.loads((root / freeze.GATE_FREEZE).read_text())
            before_entry = freeze.load_record(root)['entries']['gateA']
            before_text = (root / freeze.PROTOCOL).read_text()
            gate = self._refreeze(root, self._report())
            v2 = StopRuleV2Tests.V2
            self.assertEqual(gate['arm']['stopAfterFirstAttempt'],
                             {'rule': 'if-t024-passed', 'report': freeze.STOP_REPORT_2, 't024ProtocolSha256': v2})
            for key in before_gate:
                if key not in ('arm', 'protocolSha256'):
                    self.assertEqual(gate[key], before_gate[key], key)
            self.assertEqual({k: v for k, v in gate['arm'].items() if k != 'stopAfterFirstAttempt'},
                             {k: v for k, v in before_gate['arm'].items() if k != 'stopAfterFirstAttempt'})
            entry = freeze.load_record(root)['entries']['gateA']
            for key in ('pluginCommit', 'files', 'partitionSeed', 'developCommit', 'task', 'gateFreeze'):
                self.assertEqual(entry[key], before_entry[key], key)
            self.assertEqual(entry['supersedes'], [{k: before_entry[k] for k in
                                                    ('protocolSha256', 'gateFreezeSha256', 'developCommit')}])
            text = (root / freeze.PROTOCOL).read_text()
            self.assertNotIn(before_gate['arm']['stopAfterFirstAttempt']['t024ProtocolSha256'],
                             text.split(freeze.REFREEZE_HEADING)[0])
            self.assertEqual(text.count(freeze.REFREEZE_HEADING), 1)
            changed = [line for line in text.splitlines() if line not in before_text.splitlines()]
            self.assertEqual(len(changed), 3, changed)
            self.assertTrue(freeze.check_gate_a_frozen(root, require_frozen=True)['frozen'])
            with self.assertRaises(pilot.PilotError) as caught:  # a second re-freeze is refused
                self._refreeze(root, self._report())
            self.assertEqual(caught.exception.code, 'gate-a-already-frozen')

    def test_a_failing_or_mismatched_v2_report_is_refused(self):
        import tempfile
        for report in (self._report(passed=False), self._report(protocolSha256='b' * 64), self._report(task='T022'),
                       mock.Mock(returncode=128, stdout=b''), mock.Mock(returncode=0, stdout=b'not json')):
            with tempfile.TemporaryDirectory() as tmp:
                root = self._tree(tmp)
                before = {p: (root / p).read_bytes() for p in (freeze.PROTOCOL, freeze.GATE_FREEZE, freeze.FREEZE)}
                with self.assertRaises(pilot.PilotError) as caught:
                    self._refreeze(root, report)
                self.assertEqual(caught.exception.code, 'gate-a-stop-report')
                self.assertEqual(before, {p: (root / p).read_bytes() for p in before})


class StopDecisionTests(unittest.TestCase):
    def test_a_run_keeps_its_first_stop_decision(self):
        import os
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(os.path.realpath(tmp)) / 'home'
            self.assertTrue(gate_run._run_stop_decision(home, 'r1', True))
            self.assertTrue(gate_run._run_stop_decision(home, 'r1', True))
            with self.assertRaises(pilot.PilotError) as caught:
                gate_run._run_stop_decision(home, 'r1', False)
            self.assertEqual(caught.exception.code, 'gate-a-stop-mixed')

    def test_the_decision_does_not_break_the_run_store_listing(self):
        import os
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(os.path.realpath(tmp)) / 'home'
            gate_run._run_stop_decision(home, 'r1', True)
            self.assertEqual(gate_run.store_mod.list_runs(home), [])


class ZeroRuleWrappingTests(unittest.TestCase):
    def test_wrapped_and_reworded_rules_are_refused(self):
        for text in ('The gate needs that no\nprompt is 0/3 here.', 'no prompts are 0/3', 'no prompt scores 0 of 3',
                     'None of the prompts is 0/3.', 'the gate requires that no prompt is 0/3; the reserve is not used.'):
            with self.assertRaises(freeze.FreezeError, msg=text):
                freeze.check_protocol_text(text)


if __name__ == '__main__':
    unittest.main()
