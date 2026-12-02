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
        record = {'arm': {'stopAfterFirstAttempt': {'report': gate_run.STOP_REPORT, 't024ProtocolSha256': 'a' * 64}}}
        cases = [(1, b''), (0, b'not json'), (0, json.dumps({'task': 'T024', 'passed': False,
                                                              'protocolSha256': 'a' * 64}).encode()),
                 (0, json.dumps({'task': 'T024', 'passed': True, 'protocolSha256': 'b' * 64}).encode())]
        for code, out in cases:
            with mock.patch.object(gate_run.pilot_run, 'git', return_value=mock.Mock(returncode=code, stdout=out)):
                self.assertFalse(gate_run.stop_applies(ROOT, record))
        good = json.dumps({'task': 'T024', 'passed': True, 'protocolSha256': 'a' * 64}).encode()
        with mock.patch.object(gate_run.pilot_run, 'git', return_value=mock.Mock(returncode=0, stdout=good)):
            self.assertTrue(gate_run.stop_applies(ROOT, record))


if __name__ == '__main__':
    unittest.main()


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


class ZeroRuleWrappingTests(unittest.TestCase):
    def test_wrapped_and_reworded_rules_are_refused(self):
        for text in ('The gate needs that no\nprompt is 0/3 here.', 'no prompts are 0/3', 'no prompt scores 0 of 3',
                     'None of the prompts is 0/3.', 'the gate requires that no prompt is 0/3; the reserve is not used.'):
            with self.assertRaises(freeze.FreezeError, msg=text):
                freeze.check_protocol_text(text)
