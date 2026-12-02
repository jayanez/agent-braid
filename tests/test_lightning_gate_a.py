# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-090 T009: gate A analysis (REQ-001, REQ-004, REQ-006, REQ-023, REQ-025, REQ-026, REQ-028, REQ-030, REQ-038).

No host, no rollout: outcomes are given per (prompt, repetition), as the runner's slot ledger records them.
"""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from agent_braid import lightning_gate_a as gate_a
from agent_braid import lightning_redact as redact
from agent_braid import lightning_runner as runner
from tests.test_lightning_drift import drift_value
from tests.test_lightning_runner import RunGateFixture

ROOT = Path(__file__).resolve().parents[1]
RUN_ID = 'gate-a-run-1'
# The T001 values (OD-1, OD-2, OD-13), given here as the frozen protocol would give them.
# The frozen reserve in its per-class draw order (OD-8: 5 prompts), and the OD-18 (a) safeguard record.
DRIFT = drift_value()
DRIFT_PROTOCOL = runner.DriftProtocol.parse(DRIFT)
SNAPSHOT = DRIFT['model'] + '-20261101'  # the model the split's slots reported
SPLIT_LEDGER = [{'event': 'slot', 'session': 1, 'key': 'arm|p000|1|0', 'valid': True, 'serverModel': SNAPSHOT}]
RESERVE_TEXT = {rid: f'Reserve prompt {rid} naming Agent Braid.'.encode() for rid in ('r0', 'r1', 'r2', 'r3', 'r4')}
RESERVE = [(rid, cls, hashlib.sha256(RESERVE_TEXT[rid]).hexdigest())
           for rid, cls in (('r0', 'c0'), ('r1', 'c1'), ('r2', 'c0'), ('r3', 'c2'), ('r4', 'c0'))]
SAFEGUARD_PATH = 'specs/090-lightning-evaluation-v2/evidence/od18-validity-review.md'
SAFEGUARD_TEXT = '# OD-18 (a) outcome-blind validity review\n\nEvery split and reserve prompt reviewed.\n'
SAFEGUARD = {'option': 'a', 'path': SAFEGUARD_PATH,
             'sha256': hashlib.sha256(SAFEGUARD_TEXT.encode()).hexdigest()}
# The OD-9 twin (20 x 1, margin 0.10). The shipped-build arm's invocation rate is a test value: T020 has not run.
TWIN = [(f't{i:02d}', hashlib.sha256(f'Twin prompt {i} naming Agent Braid.'.encode()).hexdigest()) for i in range(20)]
PILOT_PATH = 'specs/090-lightning-evaluation-v2/evidence/noise-pilot.json'
PILOT_TEXT = '{"shippedArmInvocationRate": 0.95}\n'
TRIPWIRE = {'twinSize': 20, 'repetitions': 1, 'margin': 0.10, 'shippedArmInvocationRate': 0.95,
            'pilotRecordPath': PILOT_PATH, 'pilotRecordSha256': hashlib.sha256(PILOT_TEXT.encode()).hexdigest(),
            'twinSha256': gate_a.twin_sha256(TWIN)}
TWIN_RUN = 'gate0-twin-run-1'
BLOCK = {'schema': gate_a.PROTOCOL_SCHEMA, 'alpha': 0.05, 'tau': 0.04, 'splitSize': 100, 'reserveSize': 5,
         'replacementCap': 3, 'reserveSha256': gate_a.reserve_sha256(RESERVE), 'safeguard': SAFEGUARD,
         'tripwire': TRIPWIRE}


def invocations(invoked: int, n: int = 20):
    """Twin results: the first ``invoked`` rollouts invoked the plugin, the rest did not."""
    return {pid: i < invoked for i, (pid, _) in enumerate(TWIN[:n])}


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


SAFE = tempfile.TemporaryDirectory()  # a checkout holding the OD-18 safeguard record
SAFE_ROOT = Path(SAFE.name)


def setUpModule():
    (SAFE_ROOT / SAFEGUARD_PATH).parent.mkdir(parents=True, exist_ok=True)
    (SAFE_ROOT / SAFEGUARD_PATH).write_text(SAFEGUARD_TEXT)


def tearDownModule():
    SAFE.cleanup()


def check(rid, root=None, **override):
    """The pre-run check of one reserve prompt, on the split's host, version and reported model unless overridden."""
    kwargs = {'prompt_id': rid, 'prompt_bytes': RESERVE_TEXT.get(rid, b''), 'drift': DRIFT_PROTOCOL,
              'ledger': SPLIT_LEDGER, 'host': 'claude-code', 'version': DRIFT['hostCliVersion'], 'model': SNAPSHOT}
    return gate_a.check_replacement(root or SAFE_ROOT, protocol(), RESERVE, **{**kwargs, **override})


def score(proto, prompts, outcomes, reviews, *, run=None, ledger=(), slots=(), events=(), redactor=REDACTOR,
          reserve=RESERVE, reserve_outcomes=None, checks=None, root=None, tripwire='pass'):
    """Gate A over a session ledger that the runner's drift verdict reads as clean unless one is given; each reserve
    prompt that ran gets its replacement check unless ``checks`` is given."""
    reserve_outcomes = reserve_outcomes or {}
    checks = [check(rid) for rid in reserve_outcomes] if checks is None else checks
    if tripwire == 'pass':
        tripwire = gate_a.tripwire(proto, TWIN, invocations(20), run_id=TWIN_RUN)
    return gate_a.analyse(root or SAFE_ROOT, proto, RECORD, run or run_record(), prompts, outcomes, reviews,
                          ledger=list(ledger), slots=list(slots), redactor=redactor, events=events, reserve=reserve,
                          reserve_outcomes=reserve_outcomes, replacement_checks=checks, tripwire_record=tripwire)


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
                         {'splitSize': 10.0}, {'schema': 'other'}, {'extra': 1}, {'reserveSize': 0},
                         {'replacementCap': -1}, {'replacementCap': 6}, {'reserveSha256': 'x'},
                         {'safeguard': {**SAFEGUARD, 'option': 'c'}}, {'safeguard': {**SAFEGUARD, 'path': '/abs'}},
                         {'safeguard': {**SAFEGUARD, 'sha256': None}}, {'safeguard': None},
                         {'tripwire': {**TRIPWIRE, 'margin': 0}}, {'tripwire': {**TRIPWIRE, 'margin': 1}},
                         {'tripwire': {**TRIPWIRE, 'shippedArmInvocationRate': 1.2}},
                         {'tripwire': {**TRIPWIRE, 'shippedArmInvocationRate': 0.05}},  # threshold not positive
                         {'tripwire': {**TRIPWIRE, 'repetitions': 2}}, {'tripwire': {**TRIPWIRE, 'twinSize': 0}},
                         {'tripwire': {**TRIPWIRE, 'twinSize': 30}}, {'tripwire': {**TRIPWIRE, 'margin': 0.15}},
                         {'tripwire': {**TRIPWIRE, 'pilotRecordPath': '../x'}},
                         {'tripwire': {**TRIPWIRE, 'pilotRecordSha256': 'x'}}, {'tripwire': {**TRIPWIRE, 'extra': 1}},
                         {'tripwire': None}):
            with self.subTest(override=override):
                self.assertEqual(code_of(self, protocol, **override), 'protocol-invalid')

    def test_load_reads_the_frozen_block(self):
        with tempfile.TemporaryDirectory() as tmp:
            fx = RunGateFixture(Path(tmp))
            sha = gate_a.GateAProtocol.parse(BLOCK).sha256
            fx.write_protocol([r['sha256'] for r in fx.records] + [sha])
            fx.write_freeze(gateA=BLOCK)
            fx.yes(fx.line(run_id=RUN_ID))
            self.assertEqual(code_of(self, gate_a.load_protocol, fx.root, fx.gate(), RUN_ID),
                             'protocol-not-frozen')  # the T020 pilot record is not there yet
            fx.write(PILOT_PATH, PILOT_TEXT + ' ')
            self.assertEqual(code_of(self, gate_a.load_protocol, fx.root, fx.gate(), RUN_ID), 'protocol-not-frozen')
            fx.write(PILOT_PATH, PILOT_TEXT)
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

def label(pid, value='instrument'):
    return gate_a.review_record(pid, value, 'redacted transcript', redactor=REDACTOR)


def with_instrument(*zero_ids):
    """A split at 3/3 except the given prompts at 0/3, each reviewed `instrument`."""
    prompts, outcomes = split(100, 0)
    for pid in zero_ids:
        outcomes[pid] = {1: False, 2: False, 3: False}
    return prompts, outcomes, [label(pid) for pid in zero_ids]


def ran(valid):
    return {rep: rep <= valid for rep in (1, 2, 3)}


class ReserveTests(unittest.TestCase):
    """SPEC-090 T010 (REQ-005; SC-007, SC-008, SC-055, SC-056); OD-8 reserve 5, cap 3; OD-18 (a)."""

    def test_instrument_counts_as_zero_and_reserve_results_are_report_only(self):  # SC-007
        # p000 and p004 (class c0) at 0/3, both `instrument`: the verdict still counts both as 0/3 and stays
        # missed, although dropping them would leave 98/98 passing; the reserve results appear in the report only.
        prompts, outcomes, reviews = with_instrument('p000', 'p004')
        report = score(protocol(), prompts, outcomes, reviews, reserve_outcomes={'r0': ran(3), 'r2': ran(3)})
        self.assertEqual((report['verdict'], report['passing'], report['zeroPrompts']),
                         ('missed', 98, ['p000', 'p004']))
        self.assertEqual(report['reasons'], ['allFailUpperBound'])
        self.assertEqual([(r['replaces'], r['reserve'], r['pass']) for r in report['replacements']],
                         [('p000', 'r0', True), ('p004', 'r2', True)])
        self.assertEqual((report['replacementCount'], report['replacementCap']), (2, 3))
        self.assertNotIn('r0', report['perPrompt'])
        # the reserve outcome moves no bound and no class (both reserve prompts at 0/3 and unreviewed now)
        same = score(protocol(), prompts, outcomes, reviews, reserve_outcomes={'r0': ran(0), 'r2': ran(0)})
        for key in ('passing', 'passingShareLowerBound', 'allFailUpperBound', 'conditions'):
            self.assertEqual(same[key], report[key])

    def test_next_reserve_prompt_of_the_same_class_in_draw_order(self):  # SC-055
        prompts, outcomes, reviews = with_instrument('p001')  # class c1
        report = score(protocol(), prompts, outcomes, reviews)
        self.assertEqual(report['verdict'], 'held')  # the drawn reserve prompt has not run yet
        self.assertEqual(report['reasons'], ['unfilled-slot:r1#1', 'unfilled-slot:r1#2', 'unfilled-slot:r1#3'])
        self.assertEqual([(r['replaces'], r['reserve'], r['class']) for r in report['replacements']],
                         [('p001', 'r1', 'c1')])
        # a reserve prompt that is itself `instrument` is replaced by the next one of its class and counts
        prompts, outcomes, reviews = with_instrument('p000')
        report = score(protocol(), prompts, outcomes, reviews + [label('r0')],
                       reserve_outcomes={'r0': ran(0), 'r2': ran(2)})
        self.assertEqual([(r['replaces'], r['reserve']) for r in report['replacements']],
                         [('p000', 'r0'), ('r0', 'r2')])
        self.assertEqual(report['replacementCount'], 2)
        self.assertEqual(report['verdict'], 'missed')  # p000 still counts 0/3 (one 0/3 fails tau 0.04)
        # an unreviewed 0/3 reserve prompt holds the verdict like any 0/3 prompt
        held = score(protocol(), prompts, outcomes, reviews, reserve_outcomes={'r0': ran(0)})
        self.assertEqual(held['reasons'], ['unreviewed-zero-prompt:r0'])
        # a reserve prompt that was not drawn never runs
        self.assertEqual(code_of(self, score, protocol(), prompts, outcomes, reviews,
                                 reserve_outcomes={'r0': ran(3), 'r4': ran(3)}), 'outcome-invalid')

    def test_a_class_without_reserve_left_is_reported(self):
        prompts, outcomes, reviews = with_instrument('p002')  # class c2: r3 only
        report = score(protocol(), prompts, outcomes, reviews + [label('r3')], reserve_outcomes={'r3': ran(0)})
        self.assertEqual(report['reserveUnavailable'], ['r3'])
        self.assertEqual(report['verdict'], 'missed')
        prompts, outcomes, reviews = with_instrument('p003')  # class c3 has no reserve prompt
        report = score(protocol(), prompts, outcomes, reviews)
        self.assertEqual((report['reserveUnavailable'], report['replacements'], report['verdict']),
                         (['p003'], [], 'missed'))

    def test_cap_exceeded_invalidates(self):  # SC-008
        ids = ('p000', 'p001', 'p002', 'p004')  # four `instrument` findings above the cap of three
        prompts, outcomes, reviews = with_instrument(*ids)
        report = score(protocol(), prompts, outcomes, reviews)
        self.assertEqual((report['verdict'], report['reasons']), ('invalidated', ['replacement-cap-exceeded']))
        self.assertEqual(report['replacementCount'], 4)
        self.assertEqual(len(report['replacements']), 3)  # no reserve prompt is drawn above the cap
        prompts, outcomes, reviews = with_instrument(*ids[:3])
        control = score(protocol(), prompts, outcomes, reviews,
                        reserve_outcomes={'r0': ran(3), 'r1': ran(3), 'r3': ran(3)})
        self.assertEqual(control['verdict'], 'missed')  # three findings stay within the cap
        # a replaced reserve prompt counts toward the cap
        prompts, outcomes, reviews = with_instrument('p000', 'p001', 'p002')
        report = score(protocol(), prompts, outcomes, reviews + [label('r0')],
                       reserve_outcomes={'r0': ran(0), 'r1': ran(3), 'r3': ran(3)})
        self.assertEqual((report['verdict'], report['replacementCount']), ('invalidated', 4))

    def test_a_pin_change_before_the_reserve_run_invalidates(self):  # SC-008, SC-055
        self.assertEqual(check('r1')['pin'], 'same')  # control: the split's host, version and reported model
        changes = {'version': DRIFT['hostCliVersion'] + 'x', 'model': DRIFT['model'] + '-20261215',
                   'host': 'opencode'}  # a new dated snapshot of the pinned model is a model change
        for key, value in [*changes.items(), ('version', None), ('model', None), ('model', 'claude-sonnet-5-5')]:
            with self.subTest(**{key: value}):
                self.assertEqual(check('r1', **{key: value})['pin'], 'changed')
        prompts, outcomes, reviews = with_instrument('p001')
        report = score(protocol(), prompts, outcomes, reviews, reserve_outcomes={'r1': ran(3)},
                       checks=[check('r1', model=DRIFT['model'] + '-20261215')])
        self.assertEqual((report['verdict'], report['reasons']), ('invalidated', ['reserve-pin-changed']))
        self.assertEqual(report['replacementChecks'][0]['pin'], 'changed')
        self.assertEqual(code_of(self, check, 'r1', ledger=[]), 'split-model-unknown')

    def test_the_reserve_runs_on_its_frozen_bytes(self):  # SC-055
        self.assertEqual(code_of(self, check, 'r1', prompt_bytes=RESERVE_TEXT['r1'] + b' edited'), 'reserve-mismatch')
        self.assertEqual(code_of(self, check, 'p000'), 'reserve-mismatch')
        prompts, outcomes, reviews = with_instrument('p001')
        for checks in ([], [check('r1'), check('r1')], [{**check('r1'), 'promptSha256': '0' * 64}],
                       [{**check('r1'), 'pin': 'unknown'}]):
            with self.subTest(checks=len(checks)):
                self.assertEqual(code_of(self, score, protocol(), prompts, outcomes, reviews,
                                         reserve_outcomes={'r1': ran(3)}, checks=checks), 'replacement-unchecked')

    def test_replacement_needs_the_safeguard_record(self):  # SC-056
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with self.assertRaises(gate_a.GateAError) as caught:
                check('r1', root=root)
            self.assertEqual(caught.exception.code, 'safeguard-record-missing')
            self.assertIn(SAFEGUARD_PATH, str(caught.exception))
            prompts, outcomes, reviews = with_instrument('p001')  # analyse refuses a drawn replacement too
            self.assertEqual(code_of(self, score, protocol(), prompts, outcomes, reviews, root=root),
                             'safeguard-record-missing')
            self.assertEqual(score(protocol(), *split(100, 0), [], root=root)['verdict'], 'met')  # nothing drawn
            (root / SAFEGUARD_PATH).parent.mkdir(parents=True)
            (root / SAFEGUARD_PATH).write_text(SAFEGUARD_TEXT + 'edited\n')
            self.assertEqual(code_of(self, check, 'r1', root=root), 'safeguard-record-missing')
            outside = Path(tmp).parent / 'od18-outside.md'  # a symbolic link out of the checkout is refused
            outside.write_text(SAFEGUARD_TEXT)
            try:
                (root / SAFEGUARD_PATH).unlink()
                (root / SAFEGUARD_PATH).symlink_to(outside)
                self.assertEqual(code_of(self, check, 'r1', root=root), 'safeguard-record-missing')
                (root / SAFEGUARD_PATH).unlink()
                (root / SAFEGUARD_PATH).write_text(SAFEGUARD_TEXT)  # control
                self.assertEqual(check('r1', root=root)['pin'], 'same')
            finally:
                outside.unlink()

    def test_cap_zero_draws_nothing_and_one_finding_invalidates(self):
        zero_cap = protocol(replacementCap=0)
        prompts, outcomes, reviews = with_instrument('p001')
        report = score(zero_cap, prompts, outcomes, reviews)
        self.assertEqual((report['verdict'], report['replacements'], report['replacementCount']),
                         ('invalidated', [], 1))

    def test_the_reserve_is_the_frozen_one(self):
        prompts, outcomes, reviews = with_instrument('p001')
        digest = RESERVE[4][2]
        for reserve in (RESERVE[:4], list(reversed(RESERVE)), RESERVE[:4] + [('r4', 'c1', digest)],
                        RESERVE[:4] + [('p000', 'c0', digest)], RESERVE[:4] + [('r4', 'c0', '0' * 64)],
                        [(rid, cls) for rid, cls, _ in RESERVE]):
            with self.subTest(reserve=reserve):
                self.assertEqual(code_of(self, score, protocol(), prompts, outcomes, reviews, reserve=reserve),
                                 'reserve-mismatch')
        self.assertEqual(score(protocol(), *split(100, 0), [], reserve=RESERVE)['verdict'], 'met')  # control


class TripwireTests(unittest.TestCase):
    """SPEC-090 T013 (REQ-015, SC-020): the gate A Gate 0 invocation tripwire; OD-9 twin 20 x 1, margin 0.10."""

    def test_threshold_is_the_shipped_arm_rate_minus_the_margin(self):  # SC-020
        result = gate_a.tripwire(protocol(), TWIN, invocations(17), run_id=TWIN_RUN)  # 17/20 = 0.95 - 0.10 exactly
        self.assertEqual((result['gate'], result['invoked'], result['rollouts']), ('A', 17, 20))
        self.assertAlmostEqual(result['threshold'], 0.85)
        self.assertTrue(result['passes'])
        gate_a.require_tripwire(protocol(), result)
        failing = gate_a.tripwire(protocol(), TWIN, invocations(16), run_id=TWIN_RUN)  # 0.80 below the threshold
        self.assertFalse(failing['passes'])
        self.assertEqual(code_of(self, gate_a.require_tripwire, protocol(), failing), 'tripwire-failed')
        other = protocol(tripwire={**TRIPWIRE, 'margin': 0.20})  # the threshold is read from the protocol
        self.assertTrue(gate_a.tripwire(other, TWIN, invocations(15), run_id=TWIN_RUN)['passes'])
        self.assertFalse(gate_a.tripwire(protocol(), TWIN, invocations(15), run_id=TWIN_RUN)['passes'])
        # 0.55 - 0.10 is 0.45000000000000007 in floats; the exact threshold 9/20 lets 9 of 20 pass
        exact = protocol(tripwire={**TRIPWIRE, 'shippedArmInvocationRate': 0.55})
        self.assertTrue(gate_a.tripwire(exact, TWIN, invocations(9), run_id=TWIN_RUN)['passes'])
        self.assertFalse(gate_a.tripwire(exact, TWIN, invocations(8), run_id=TWIN_RUN)['passes'])

    def test_a_missing_result_is_not_an_invocation(self):
        results = invocations(18)
        results['t00'] = results['t01'] = None  # two missing results leave 16/20
        result = gate_a.tripwire(protocol(), TWIN, results, run_id=TWIN_RUN)
        self.assertEqual((result['invoked'], result['missing'], result['passes']), (16, 2, False))

    def test_a_failing_or_absent_tripwire_refuses_the_held_out_run(self):  # SC-020
        prompts, outcomes = split(100, 0)
        failing = gate_a.tripwire(protocol(), TWIN, invocations(10), run_id=TWIN_RUN)
        self.assertEqual(code_of(self, score, protocol(), prompts, outcomes, [], tripwire=failing), 'tripwire-failed')
        self.assertEqual(code_of(self, score, protocol(), prompts, outcomes, [], tripwire=None), 'tripwire-missing')
        report = score(protocol(), prompts, outcomes, [])  # control: a passing tripwire is reported
        self.assertEqual((report['verdict'], report['tripwire']['passes']), ('met', True))

    def test_the_twin_is_the_frozen_one_and_complete(self):
        for twin in (TWIN[:19], list(reversed(TWIN)), TWIN[:19] + [('t19', '0' * 64)], [pid for pid, _ in TWIN],
                     TWIN[:19] + [TWIN[0]]):
            with self.subTest(size=len(twin)):
                self.assertEqual(code_of(self, gate_a.tripwire, protocol(), twin, invocations(20), run_id=TWIN_RUN),
                                 'twin-mismatch')
        for results in (invocations(20, n=19), {**invocations(20), 'x': True}, {**invocations(20), 't00': 1}):
            with self.subTest(results=len(results)):
                self.assertEqual(code_of(self, gate_a.tripwire, protocol(), TWIN, results, run_id=TWIN_RUN),
                                 'twin-incomplete')
        self.assertEqual(code_of(self, gate_a.tripwire, protocol(), TWIN, invocations(20), run_id=''),
                         'twin-incomplete')
        duplicated = TWIN[:19] + [TWIN[0]]  # even a twin frozen with a repeated prompt is refused
        frozen = protocol(tripwire={**TRIPWIRE, 'twinSha256': gate_a.twin_sha256(duplicated)})
        self.assertEqual(code_of(self, gate_a.tripwire, frozen, duplicated, invocations(19), run_id=TWIN_RUN),
                         'twin-mismatch')

    def test_one_threshold_is_not_applied_to_both_gates(self):  # REQ-015: gate B uses SPEC-091 REQ-015
        result = gate_a.tripwire(protocol(), TWIN, invocations(20), run_id=TWIN_RUN)
        for forged in ({**result, 'gate': 'B'}, {**result, 'threshold': 0.5}, {**result, 'twinSha256': 'c' * 64},
                       {**result, 'invoked': 10}, {**result, 'passes': True, 'invoked': 3, 'rate': 0.15},
                       {**result, 'results': {**result['results'], 't00': False}},  # counts no longer match
                       {**result, 'runId': ''}, {k: v for k, v in result.items() if k != 'results'}):
            with self.subTest(forged=forged):
                self.assertEqual(code_of(self, gate_a.require_tripwire, protocol(), forged), 'tripwire-invalid')
        other = protocol(tripwire={**TRIPWIRE, 'margin': 0.20})
        self.assertEqual(code_of(self, gate_a.require_tripwire, other, result), 'tripwire-invalid')



# --- static Gate 0 (T023, SC-052) and the gate A prompt sets (T022 prerequisites) --------------------------------

GATE_A_FREEZE = json.loads((ROOT / gate_a.GATE_A_FREEZE).read_text())
FROZEN = gate_a.GateAProtocol.parse(GATE_A_FREEZE['gateA'])
SPLIT_CASES = json.loads((ROOT / GATE_A_FREEZE['prompts']['split']['path']).read_text())['cases']


def always(value):
    return lambda case, kind, request: value


class Gate0Tests(unittest.TestCase):
    def test_static_gate0(self):  # SC-052: the frozen split, the real analyze-work service, zero rollouts
        report = gate_a.run_static_gate0(ROOT)
        self.assertTrue(report['passed'])
        self.assertEqual((report['rollouts'], report['prompts'], report['referenceFailures']), (0, 100, []))
        self.assertEqual(set(report['nulls']), {c['class'] for c in SPLIT_CASES})
        for cls, entry in report['nulls'].items():
            self.assertEqual(entry['null'], gate_a.CLASS_NULLS[cls])
            self.assertEqual(entry['unexpectedPasses'], [])
            self.assertTrue(entry['missesGate'])
        self.assertEqual(report['splitSha256'], GATE_A_FREEZE['prompts']['split']['sha256'])

    def test_the_recorded_report_is_the_frozen_split_report(self):
        recorded = json.loads((ROOT / gate_a.STATIC_REPORT).read_text())
        self.assertEqual(recorded, json.loads(json.dumps(gate_a.run_static_gate0(ROOT))))

    def test_a_failing_reference_fails_static_gate0(self):
        report = gate_a.static_gate0(FROZEN, SPLIT_CASES, always(False))
        self.assertFalse(report['passed'])
        self.assertEqual(len(report['referenceFailures']), 100)

    def test_a_null_that_passes_its_class_fails_static_gate0(self):
        report = gate_a.static_gate0(FROZEN, SPLIT_CASES, always(True))  # every request valid, nulls included
        self.assertFalse(report['passed'])
        self.assertEqual(report['referenceFailures'], [])
        self.assertTrue(all(e['unexpectedPasses'] for c, e in report['nulls'].items() if e['null'] != 'no-call'))

    def test_a_split_prompt_without_a_reference_is_refused(self):
        cases = [dict(SPLIT_CASES[0], expect=None) if i == 0 else c for i, c in enumerate(SPLIT_CASES)]
        del cases[0]['expect']
        self.assertEqual(code_of(self, gate_a.static_gate0, FROZEN, cases, always(True)), 'static-reference-missing')

    def test_a_split_of_another_size_or_class_is_refused(self):
        self.assertEqual(code_of(self, gate_a.static_gate0, FROZEN, SPLIT_CASES[:99], always(True)),
                         'split-size-mismatch')
        cases = [dict(SPLIT_CASES[0], **{'class': 'new-class'}), *SPLIT_CASES[1:]]
        self.assertEqual(code_of(self, gate_a.static_gate0, FROZEN, cases, always(True)), 'static-null-missing')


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
            runner.RunGate('SPEC-090', task, gate_a.GATE_A_FREEZE)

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
                                runner.RunGate('SPEC-091', 'T007', gate_a.GATE_A_FREEZE))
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


if __name__ == '__main__':
    unittest.main()
