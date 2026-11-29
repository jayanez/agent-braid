# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-090 T009: gate A analysis (REQ-001, REQ-004, REQ-006, REQ-023, REQ-025, REQ-026, REQ-028, REQ-030, REQ-038).

No host, no rollout: outcomes are given per (prompt, repetition), as the runner's slot ledger records them.
"""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from agent_braid import lightning_gate_a as gate_a
from agent_braid import lightning_redact as redact
from agent_braid import lightning_runner as runner
from tests.test_lightning_runner import RunGateFixture

ROOT = Path(__file__).resolve().parents[1]
RUN_ID = 'gate-a-run-1'
# The T001 values (OD-1, OD-2, OD-13), given here as the frozen protocol would give them.
BLOCK = {'schema': gate_a.PROTOCOL_SCHEMA, 'alpha': 0.05, 'tau': 0.04, 'splitSize': 100}


def protocol(**override):
    return gate_a.GateAProtocol.parse({**BLOCK, **override})


def run_record(protocol_sha='a' * 64, **override):
    return {'specification': 'SPEC-090', 'task': 'T017', 'runId': RUN_ID, 'protocolSha256': protocol_sha,
            'promptSet': 'spec090-gate-a', **override}


RECORD = {key: value for key, value in run_record().items() if key != 'promptSet'}  # as check_run_gate returns it
REDACTOR = redact.Redactor(b'\0' * 16, home='/nonexistent-home')
CLOSE = {'hold': [{'event': 'close', 'action': 'hold'}], 'invalidate': [{'event': 'close', 'action': 'invalidate'}],
         'spent': [{'event': 'spent', 'reason': 'invalidated'}],
         'cleared': [{'event': 'close', 'action': 'hold'}, {'event': 'rebaseline'}]}


def score(proto, prompts, outcomes, reviews, *, run=None, ledger=(), slots=(), events=(), redactor=REDACTOR):
    """Gate A over a session ledger that the runner's drift verdict reads as clean unless one is given."""
    return gate_a.analyse(proto, RECORD, run or run_record(), prompts, outcomes, reviews, ledger=list(ledger),
                          slots=list(slots), redactor=redactor, events=events)


def split(passing: int, zero: int, n: int = 100, classes: int = 4, fail_valid: int = 1):
    """n prompts in round-robin classes: ``passing`` at 3/3, ``zero`` at 0/3, the rest at ``fail_valid``/3."""
    prompts, outcomes = {}, {}
    for i in range(n):
        pid = f'p{i:03d}'
        prompts[pid] = f'c{i % classes}'
        valid = 3 if i < passing else 0 if i < passing + zero else fail_valid
        outcomes[pid] = {rep: rep <= valid for rep in (1, 2, 3)}
    return prompts, outcomes


def reviewed(outcomes, label='model'):
    zero = [pid for pid, reps in outcomes.items() if not any(reps.values())]
    return [gate_a.review_record(pid, label, 'redacted transcript', redactor=REDACTOR) for pid in zero]


def analyse(passing=100, zero=0, *, proto=None, reviews=None, ledger=(), events=(), **split_kw):
    prompts, outcomes = split(passing, zero, **split_kw)
    proto = proto or protocol(splitSize=len(prompts))
    return score(proto, prompts, outcomes, reviewed(outcomes) if reviews is None else reviews, ledger=ledger,
                 events=events)


def code_of(test, call, *args, **kwargs):
    with test.assertRaises(gate_a.GateAError) as caught:
        call(*args, **kwargs)
    return caught.exception.code


class GateATests(unittest.TestCase):
    def test_majority_pass_per_prompt(self):  # SC-001
        self.assertTrue(gate_a.prompt_passes({1: True, 2: True, 3: False}))
        self.assertFalse(gate_a.prompt_passes({1: True, 2: False, 3: None}))  # a missing result is a failed repetition
        self.assertFalse(gate_a.prompt_passes({1: True, 2: False, 3: False}))
        self.assertTrue(gate_a.prompt_passes({1: None, 2: True, 3: True}))
        prompts, outcomes = split(0, 0, n=2, classes=1)
        outcomes = {'p000': {1: True, 2: True, 3: False}, 'p001': {1: True, 2: False, 3: None}}
        report = score(protocol(splitSize=2), prompts, outcomes, [])
        self.assertEqual({p: r['pass'] for p, r in report['perPrompt'].items()}, {'p000': True, 'p001': False})
        self.assertEqual(report['passing'], 1)

    def test_worked_bounds_from_the_spec(self):
        report = analyse(87, 0)  # OD-1: 87/100 passes at alpha 0.05
        self.assertAlmostEqual(report['passingShareLowerBound'], 0.8013, places=4)
        self.assertTrue(report['conditions']['passingShareLowerBound'])
        self.assertEqual(report['verdict'], 'met')
        self.assertEqual(analyse(86, 0)['verdict'], 'missed')
        strict = analyse(88, 0, proto=protocol(alpha=0.025))  # 88/100 fails at alpha 0.025
        self.assertLess(strict['passingShareLowerBound'], 0.80)
        self.assertFalse(strict['conditions']['passingShareLowerBound'])
        self.assertEqual(strict['verdict'], 'missed')
        self.assertAlmostEqual(analyse(88, 0)['passingShareLowerBound'], 0.8128, places=4)  # SC-002

    def test_all_fail_edge_cases_at_n_100(self):  # OD-2: tau 0.04 lies in [U(0), U(1))
        expected = {0: (0.0295, True, 'met'), 1: (0.0466, False, 'missed'), 2: (0.0616, False, 'missed')}
        for zero, (bound, holds, verdict) in expected.items():
            with self.subTest(zero=zero):
                report = analyse(100 - zero, zero)
                self.assertAlmostEqual(report['allFailUpperBound'], bound, places=4)
                self.assertEqual(report['conditions']['allFailUpperBound'], holds)
                self.assertEqual(report['zeroPrompts'], [f'p{i:03d}' for i in range(100 - zero, 100)])
                self.assertEqual(report['verdict'], verdict)

    def test_held_until_review(self):  # SC-006
        prompts, outcomes = split(99, 1)
        report = score(protocol(), prompts, outcomes, [])
        self.assertEqual(report['verdict'], 'held')
        self.assertEqual(report['reasons'], ['unreviewed-zero-prompt:p099'])
        self.assertEqual(report['unreviewedZeroPrompts'], ['p099'])
        for label in gate_a.LABELS:  # once reviewed the bound decides; `instrument` counts as 0/3 (REQ-005 a)
            with self.subTest(label=label):
                done = score(protocol(), prompts, outcomes, reviewed(outcomes, label))
                self.assertEqual(done['verdict'], 'missed')
                self.assertEqual(done['zeroPrompts'], ['p099'])
                self.assertEqual(done['reviews'], {'p099': label})

    def test_reviews_name_only_zero_prompts_with_a_known_label(self):
        prompts, outcomes = split(99, 1)
        redactor = redact.Redactor(b'\0' * 16, home='/nonexistent-home')
        cases = {'p000': 'model', 'p099': 'unsure'}
        for pid, label in cases.items():
            with self.subTest(pid=pid):
                record = {'schema': gate_a.REVIEW_SCHEMA, 'promptId': pid, 'label': label, 'transcript': 'x'}
                self.assertEqual(code_of(self, score, protocol(), prompts, outcomes, [record]),
                                 'review-invalid')
        twice = [gate_a.review_record('p099', 'model', 't', redactor=redactor)] * 2
        self.assertEqual(code_of(self, score, protocol(), prompts, outcomes, twice),
                         'review-invalid')
        self.assertEqual(code_of(self, gate_a.review_record, 'p099', 'unsure', 't', redactor=redactor),
                         'review-invalid')

    def test_class_rule(self):  # SC-009
        # 96 prompts at 3/3 and class c0 with 4 of 10 passing: both bounds hold, the class rule does not.
        prompts = {f'p{i:03d}': ('c0' if i < 10 else f'c{1 + i % 3}') for i in range(100)}
        outcomes = {pid: {rep: True for rep in (1, 2, 3)} for pid in prompts}
        for pid in ('p004', 'p005', 'p006', 'p007', 'p008', 'p009'):
            outcomes[pid] = {1: True, 2: False, 3: False}
        report = score(protocol(), prompts, outcomes, [])
        self.assertTrue(report['conditions']['passingShareLowerBound'])
        self.assertTrue(report['conditions']['allFailUpperBound'])
        self.assertFalse(report['conditions']['classRule'])
        self.assertEqual(report['classes']['c0'], {'prompts': 10, 'passing': 4, 'holds': False})
        self.assertEqual(report['verdict'], 'missed')
        self.assertEqual(report['reasons'], ['classRule'])
        outcomes['p004'] = {1: True, 2: True, 3: False}  # control: exactly half passing holds
        self.assertEqual(score(protocol(), prompts, outcomes, [])['verdict'], 'met')

    def test_conjunctive_verdict(self):  # SC-046
        report = analyse(98, 2)  # lower bound and class rule hold, the all-fail bound exceeds tau
        self.assertTrue(report['conditions']['passingShareLowerBound'])
        self.assertTrue(report['conditions']['classRule'])
        self.assertFalse(report['conditions']['allFailUpperBound'])
        self.assertEqual(report['verdict'], 'missed')
        self.assertEqual(report['reasons'], ['allFailUpperBound'])
        self.assertEqual(analyse(100, 0)['verdict'], 'met')  # control

    def test_verdict_precedence(self):  # SC-045
        prompts, outcomes = split(99, 1)
        report = score(protocol(), prompts, outcomes, [], events=['canary-hit'])
        self.assertEqual(report['verdict'], 'invalidated')
        self.assertEqual(report['reasons'], ['canary-hit'])
        for event in gate_a.INVALIDATING_EVENTS:  # every invalidating event wins over a met run and a hold
            with self.subTest(event=event):
                self.assertEqual(analyse(100, 0, events=[event])['verdict'], 'invalidated')
                self.assertEqual(analyse(100, 0, events=[event], ledger=CLOSE['hold'])['verdict'], 'invalidated')
        for name in ('invalidate', 'spent'):  # the OD-19 invalidate action and a blocked resume, from the ledger
            with self.subTest(ledger=name):
                report = analyse(100, 0, ledger=CLOSE[name])
                self.assertEqual((report['verdict'], report['reasons']), ('invalidated', ['drift-invalidated']))
                self.assertEqual(analyse(99, 1, reviews=[], ledger=CLOSE[name])['verdict'], 'invalidated')
        self.assertEqual(analyse(50, 0, ledger=CLOSE['hold'])['verdict'], 'held')  # held over missed
        self.assertEqual(code_of(self, analyse, events=['quota-stop']), 'event-unknown')
        self.assertEqual(code_of(self, analyse, events=['resume-blocked']), 'event-unknown')  # ledger only

    def test_held_on_unfilled_slot_or_hold_action(self):  # SC-061
        prompts, outcomes = split(100, 0)
        del outcomes['p042'][3]
        report = score(protocol(), prompts, outcomes, [])
        self.assertEqual(report['verdict'], 'held')
        self.assertEqual(report['reasons'], ['unfilled-slot:p042#3'])
        self.assertEqual(report['unfilledSlots'], 1)
        report = analyse(100, 0, ledger=CLOSE['hold'])  # a session under the OD-19 hold action
        self.assertEqual((report['verdict'], report['reasons'], report['driftVerdict']),
                         ('held', ['drift-held'], 'held'))
        self.assertEqual(analyse(100, 0, ledger=CLOSE['cleared'])['verdict'], 'met')  # a re-baseline clears it
        prompts, outcomes = split(100, 0)  # a ledger slot the schedule still lacks holds as well
        report = score(protocol(), prompts, outcomes, [], slots=[runner.Slot('arm', 'p000', 1)])
        self.assertEqual((report['verdict'], report['reasons']), ('held', ['drift-held']))
        # an unfilled prompt that has no valid repetition yet is not a 0/3 prompt and is not reviewed
        prompts, outcomes = split(99, 1)
        del outcomes['p099'][2]
        report = score(protocol(), prompts, outcomes, [])
        self.assertEqual((report['verdict'], report['zeroPrompts']), ('held', []))

    def test_no_promotion(self):  # SC-030
        report = analyse(100, 0)
        self.assertEqual(report['verdict'], 'met')
        self.assertIs(report['executionAuthorization'], False)
        self.assertEqual(report['promotion'], 'none')
        source = (ROOT / 'agent_braid' / 'lightning_gate_a.py').read_text()
        for name in ('lightning_promote', 'harness_promotion', 'open(', 'write_text', 'write_bytes'):
            self.assertNotIn(name, source)  # the analysis neither imports promotion nor writes any file

    def test_no_retroactive_gate(self):  # SC-033
        v4 = json.loads((ROOT / 'specs/079-kind-choice-tool-fix/evidence/gate-v4-report.json').read_text())
        prompts, outcomes = split(100, 0)
        self.assertEqual(code_of(self, score, protocol(), prompts, outcomes, [], run=v4), 'out-of-scope')
        spec090_v4 = {**v4, 'specification': 'SPEC-090', 'task': 'T017', 'protocolSha256': 'a' * 64}
        self.assertEqual(code_of(self, score, protocol(), prompts, outcomes, [], run=spec090_v4), 'out-of-scope')
        for override in ({'specification': 'SPEC-079'}, {'task': 'T022'}, {'promptSet': 'v4-test'},
                         {'promptSet': 'v2-test'}, {'promptSet': 'v3-test'}):
            with self.subTest(override=override):
                self.assertEqual(code_of(self, gate_a.check_scope, run_record(**override), RECORD), 'out-of-scope')
        for run in ({**run_record(), 'promptSet': ['v4-test']}, {**run_record(), 'runId': 'other'}):
            self.assertEqual(code_of(self, gate_a.check_scope, run, RECORD), 'out-of-scope')
        self.assertEqual(code_of(self, gate_a.check_scope, run_record(), None), 'out-of-scope')
        gate_a.check_scope(run_record(), RECORD)  # control

    def test_review_record_redacted(self):  # SC-035
        marker = 'planted-secret-marker-7f3a9c'
        redactor = redact.Redactor(b'\1' * 16, secrets=(marker,), home='/nonexistent-home')
        transcript = f'tool output: token={marker}\nanalysis failed on schema'
        record = gate_a.review_record('p099', 'model', transcript, redactor=redactor)
        saved = json.dumps(record)
        self.assertNotIn(marker, saved)
        self.assertIn('[REDACTED:secret]', record['transcript'])
        self.assertEqual(set(record), {'schema', 'promptId', 'label', 'transcript'})
        prompts, outcomes = split(99, 1)
        self.assertEqual(score(protocol(), prompts, outcomes, [record])['reviews'],
                         {'p099': 'model'})
        unredacted = {**record, 'transcript': transcript}  # a record that bypassed the redactor is refused
        self.assertEqual(code_of(self, score, protocol(), prompts, outcomes, [unredacted],
                                 redactor=redactor), 'review-unredacted')
        self.assertEqual(code_of(self, score, protocol(), prompts, outcomes, [record], redactor=None),
                         'review-unredacted')  # no rescan without the run's redactor
        pattern = {**record, 'transcript': 'Authorization: Bearer abcdefghijklmnopqrstuvwxyz012345'}
        self.assertEqual(code_of(self, score, protocol(), prompts, outcomes, [pattern]), 'review-unredacted')
        with patch.object(redactor, 'clean', side_effect=redact.RedactionError('split across fields')):
            self.assertEqual(code_of(self, gate_a.review_record, 'p099', 'model', 't', redactor=redactor),
                             'review-unredacted')


    def test_inputs_are_checked(self):
        prompts, outcomes = split(100, 0)
        self.assertEqual(code_of(self, score, protocol(splitSize=99), prompts, outcomes, []),
                         'split-size-mismatch')
        bad = {**outcomes, 'p000': {1: True, 2: True, 4: True}}
        self.assertEqual(code_of(self, score, protocol(), prompts, bad, []), 'outcome-invalid')
        bad = {**outcomes, 'p000': {1: True, 2: 1, 3: True}}
        self.assertEqual(code_of(self, score, protocol(), prompts, bad, []), 'outcome-invalid')
        bad = {**outcomes, 'zzz': {1: True}}
        self.assertEqual(code_of(self, score, protocol(), prompts, bad, []), 'outcome-invalid')


class ProtocolTests(unittest.TestCase):
    def test_parse_and_refusals(self):
        self.assertEqual((protocol().alpha, protocol().tau, protocol().splitSize), (0.05, 0.04, 100))
        for override in ({'alpha': 0.5}, {'alpha': True}, {'tau': 0}, {'tau': 1.5}, {'splitSize': 0},
                         {'splitSize': 10.0}, {'schema': 'other'}, {'extra': 1}):
            with self.subTest(override=override):
                self.assertEqual(code_of(self, protocol, **override), 'protocol-invalid')

    def test_load_reads_the_frozen_block(self):
        with tempfile.TemporaryDirectory() as tmp:
            fx = RunGateFixture(Path(tmp))
            sha = gate_a.GateAProtocol.parse(BLOCK).sha256
            fx.write_protocol([r['sha256'] for r in fx.records] + [sha])
            fx.write_freeze(gateA=BLOCK)
            fx.yes(fx.line(run_id=RUN_ID))
            loaded, record = gate_a.load_protocol(fx.root, fx.gate(), RUN_ID)
            self.assertEqual(loaded, protocol())
            self.assertEqual(record['protocolSha256'], fx.protocol_sha)
            gate_a.check_scope(run_record(record['protocolSha256']), record)
            self.assertEqual(code_of(self, gate_a.check_scope, run_record(), record), 'out-of-scope')
            # an edited block no longer matches the hash the frozen protocol carries
            fx.write_freeze(gateA={**BLOCK, 'tau': 0.05})
            self.assertEqual(code_of(self, gate_a.load_protocol, fx.root, fx.gate(), RUN_ID), 'protocol-not-frozen')
            fx.write_freeze()
            self.assertEqual(code_of(self, gate_a.load_protocol, fx.root, fx.gate(), RUN_ID), 'protocol-not-frozen')
            self.assertEqual(code_of(self, gate_a.load_protocol, fx.root, fx.gate('T022'), RUN_ID), 'out-of-scope')
            with self.assertRaises(runner.RunnerError):  # no owner yes for this run
                gate_a.load_protocol(fx.root, fx.gate(), 'other-run')


class ReportTests(unittest.TestCase):
    def keys(self, value):
        if isinstance(value, dict):
            for key, item in value.items():
                yield key
                yield from self.keys(item)
        elif isinstance(value, list):
            for item in value:
                yield from self.keys(item)

    def test_no_threshold_share(self):  # SC-028
        report = analyse(90, 1, reviews=None)
        for key in self.keys(report):
            lowered = key.lower()
            self.assertFalse('below' in lowered or 'thresholdshare' in lowered or 'sharebelow' in lowered, key)

    def test_no_wilson_verdict(self):  # SC-031
        report = analyse(90, 1)
        self.assertEqual(report['verdictInputs'], list(gate_a.VERDICT_INPUTS))
        self.assertEqual(set(report['conditions']), set(gate_a.VERDICT_INPUTS))
        self.assertEqual(gate_a.VERDICT_INPUTS, ('passingShareLowerBound', 'allFailUpperBound', 'classRule'))
        self.assertFalse(any('wilson' in key.lower() for key in self.keys(report)))
        source = (ROOT / 'agent_braid' / 'lightning_gate_a.py').read_text()
        self.assertFalse('wilson_interval' in source or 'meets_share_and_classes' in source)  # no SPEC-078 verdict

    def test_report_schema_and_parameters(self):
        report = analyse(90, 1)
        self.assertEqual(report['schema'], gate_a.REPORT_SCHEMA)
        self.assertEqual((report['alpha'], report['tau'], report['threshold'], report['prompts']),
                         (0.05, 0.04, 0.8, 100))
        self.assertEqual(report['protocolSha256'], 'a' * 64)  # the frozen protocol the run was authorized under
        self.assertEqual(report['gateABlockSha256'], protocol().sha256)
        self.assertEqual(report['runId'], RUN_ID)
        self.assertEqual(code_of(self, score, protocol(), {}, {}, [], run={**run_record(), 'runId': ''}),
                         'out-of-scope')


if __name__ == '__main__':
    unittest.main()
