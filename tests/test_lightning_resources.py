# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-072 REQ-002 / SC-002: versioned prompt candidates and their store; SPEC-091 REQ-009, REQ-010, REQ-029
(SC-010, SC-011, SC-030): the OD-14 target kinds, their caps and the unchanged skill target."""
import json
from pathlib import Path
import stat
import subprocess
import tempfile
import unittest

from agent_braid import lightning_algorithm as algorithm
from agent_braid import lightning_arm as arm
from agent_braid import lightning_config as c
from agent_braid import lightning_levers as levers
from agent_braid import lightning_resources as r
from agent_braid import lightning_runner as runner
from agent_braid import lightning_schema as s
from agent_braid import lightning_store as st
from agent_braid.plugin_mcp import INSTRUCTIONS

ROOT = Path(__file__).resolve().parents[1]
SKILL = (ROOT / r.ORIGIN_PATH).read_text(encoding='utf-8')
NOW = '2026-11-11T10:00:00Z'


def child(parent: str, text: str, **changes) -> dict:
    value = {
        'schema': r.CANDIDATE_SCHEMA, 'sha256': r.sha256_text(text), 'parentSha256': parent,
        'originPath': r.ORIGIN_PATH, 'frontMatterSha256': 'f' * 64, 'algorithm': 'gepa', 'round': 1,
        'optimizerCalls': ['call-1'], 'optimizerTemplateSha256': 'e' * 64,
        'contaminationCheck': [{'inputSha256': 'a' * 64, 'passed': True}],
        'devScore': {'minibatch': {'d4FirstAttempt': 0.6, 'schemaValid': 1.0, 'rollouts': 10}, 'full': None},
        'paretoMember': True, 'createdAt': NOW, 'promotion': 'none', 'executionAuthorization': False}
    value.update(changes)
    return value


class CandidateRecordTests(unittest.TestCase):
    def test_seed_is_the_analyze_skill_body_and_round_trips_canonically(self):
        record, body = r.seed(SKILL, created_at=NOW)
        front, expected = r.split_skill(SKILL)
        self.assertEqual(body, expected)
        self.assertEqual(front + body, SKILL)
        self.assertEqual(record.sha256, r.sha256_text(body))
        self.assertEqual(record.value['frontMatterSha256'], r.sha256_text(front))
        raw = s.canonical_bytes(record.to_dict())
        self.assertEqual(s.canonical_bytes(r.Candidate.parse(s.loads(raw)).to_dict()), raw)

    def test_child_record_parses(self):
        seed, _ = r.seed(SKILL, created_at=NOW)
        self.assertEqual(r.Candidate.parse(child(seed.sha256, 'better guidance\n')).value['round'], 1)

    def test_malformed_records_are_refused_with_codes(self):
        seed, _ = r.seed(SKILL, created_at=NOW)
        base = child(seed.sha256, 'x\n')
        cases = {
            'record-unknown-key': dict(base, prompt='leak'),
            'record-missing-key': {k: v for k, v in base.items() if k != 'round'},
            'candidate-origin': dict(base, originPath='README.md'),
            'record-shape': dict(base, promotion='active'),
            'holdout-contamination': dict(base, contaminationCheck=[{'inputSha256': 'a' * 64, 'passed': False}]),
            'candidate-lineage': dict(base, parentSha256=None),
        }
        for code, value in cases.items():
            with self.subTest(code=code), self.assertRaises(s.LightningSchemaError) as caught:
                r.Candidate.parse(value)
            self.assertEqual(caught.exception.code, code)
        for changes in ({'parentSha256': base['sha256']}, {'optimizerTemplateSha256': None},
                        {'algorithm': 'baseline'}, {'round': 0}):
            with self.subTest(changes=changes), self.assertRaises(s.LightningSchemaError):
                r.Candidate.parse(dict(base, **changes))
        with self.assertRaises(s.LightningSchemaError):
            r.Candidate.parse(dict(base, algorithm='apo'))  # paretoMember is GEPA only
        with self.assertRaises(s.LightningSchemaError):
            r.Candidate.parse(dict(base, executionAuthorization=True))

    def test_text_must_match_its_hash(self):
        with self.assertRaises(s.LightningSchemaError) as caught:
            r.check_text('other text', r.sha256_text('text'))
        self.assertEqual(caught.exception.code, 'candidate-hash-mismatch')
        with self.assertRaises(s.LightningSchemaError):
            r.split_skill('# no front matter\n')

    def test_latest_keeps_identity_and_lineage(self):
        seed, _ = r.seed(SKILL, created_at=NOW)
        first = r.Candidate.parse(child(seed.sha256, 'x\n'))
        rescored = r.Candidate.parse(dict(child(seed.sha256, 'x\n'), paretoMember=False,
                                          createdAt='2026-11-11T11:00:00Z'))
        self.assertFalse(r.latest([seed, first, rescored])[first.sha256].value['paretoMember'])
        changed = r.Candidate.parse(child(seed.sha256, 'x\n', round=2))
        with self.assertRaises(s.LightningSchemaError) as caught:
            r.latest([seed, first, changed])
        self.assertEqual(caught.exception.code, 'candidate-immutable')
        with self.assertRaises(s.LightningSchemaError) as caught:
            r.latest([first])
        self.assertEqual(caught.exception.code, 'candidate-lineage')


class CandidateStoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name).resolve() / 'home'
        self.store = st.RunStore(self.home, 'run-1')
        self.store.create(config_digest='c' * 64, now=1000.0)
        self.seed, self.body = r.seed(SKILL, created_at=NOW)

    def tearDown(self):
        self.tmp.cleanup()

    def test_append_read_and_text_round_trip_privately(self):
        self.store.write_candidate_text(self.seed.sha256, self.body)
        self.store.write_candidate_text(self.seed.sha256, self.body)  # idempotent for identical bytes
        self.store.append('candidate', self.seed)
        self.assertEqual([c.sha256 for c in self.store.read('candidate')], [self.seed.sha256])
        self.assertEqual(self.store.candidate_text(self.seed.sha256), self.body)
        for path in (self.store.root / 'candidates', self.store.root / 'candidates.jsonl',
                     self.store.root / 'candidates' / f'{self.seed.sha256}.md'):
            self.assertEqual(stat.S_IMODE(path.stat().st_mode) & 0o077, 0, path)

    def test_record_without_text_or_with_wrong_text_is_refused(self):
        with self.assertRaises(st.StoreError) as caught:
            self.store.append('candidate', self.seed)
        self.assertEqual(caught.exception.code, 'candidate-text-missing')
        with self.assertRaises(st.StoreError) as caught:
            self.store.write_candidate_text(self.seed.sha256, self.body + 'tampered')
        self.assertEqual(caught.exception.code, 'candidate-hash-mismatch')
        self.store.write_candidate_text(self.seed.sha256, self.body)
        path = self.store.root / 'candidates' / f'{self.seed.sha256}.md'
        path.write_text(self.body + 'tampered', encoding='utf-8')
        with self.assertRaises(st.StoreError) as caught:
            self.store.candidate_text(self.seed.sha256)
        self.assertEqual(caught.exception.code, 'candidate-hash-mismatch')
        with self.assertRaises(st.StoreError):
            self.store.candidate_text('../' + 'a' * 61)

    def test_unknown_key_and_kind_mismatch_are_refused(self):
        self.store.write_candidate_text(self.seed.sha256, self.body)
        with self.assertRaises(st.StoreError) as caught:
            self.store.append('candidate', dict(self.seed.to_dict(), text='inline'))
        self.assertEqual(caught.exception.code, 'record-unknown-key')
        with self.assertRaises(st.StoreError):
            self.store.append('rollout', self.seed)
        self.assertEqual(self.store.read('candidate'), [])


# SPEC-072 configuration digests computed before SPEC-091 T006 extended `target.kind` (REQ-029).
SPEC072_CONFIG_DIGESTS = {
    'baseline': '1125c24d29d7a2f67ccbfae00fe5ab59d5f8b01446cd6fc2bc0879b740853b6c',
    'apo': '925582d8a4e90981eb47589ea8a29f3ff1a515bef449433e6d81c23c5f01b56e',
    'gepa': 'ae70f0195b4aa781a9531d908a30789ed96ab0a762aec79c97a6b61097fc54aa',
}
SPEC072_EVIDENCE = ROOT / 'specs/072-lightning-prompt-optimization/evidence'


def refused(test, code, call, *args):
    with test.assertRaises(s.LightningSchemaError) as caught:
        call(*args)
    test.assertEqual(caught.exception.code, code)


def gate_b(kind: str) -> dict:
    return c.build({'target': {'kind': kind, 'lab': 'spec091-gate-b'}, 'rollout': {'hosts': ['claude-code']},
                    'optimizer': {'host': 'claude-code'}})


class TargetTests(unittest.TestCase):
    def test_description_target_isolated(self):
        """SC-010: a description candidate changes only the description line; every other byte hashes as before."""
        split = r.split_target('skill-description', SKILL)
        self.assertEqual(split.before + split.text + split.after, SKILL)
        self.assertEqual(split.text, next(line for line in SKILL.split('\n') if line.startswith('description: '))
                         .removeprefix('description: '))
        candidate = 'Use when asked whether planned tasks can run in parallel or conflict.'
        combined = r.recombine(split, candidate)
        again = r.split_target('skill-description', combined)
        self.assertEqual((again.text, again.rest), (candidate, split.rest))
        before, after = SKILL.split('\n'), combined.split('\n')
        self.assertEqual(len(before), len(after))
        changed = [index for index, (old, new) in enumerate(zip(before, after)) if old != new]
        self.assertEqual([before[i] for i in changed], ['description: ' + split.text])
        self.assertEqual([after[i] for i in changed], ['description: ' + candidate])
        # The T004 lever overlay is this recombination with the use-case-first description.
        self.assertEqual(r.recombine(split, levers.USE_CASE_FIRST_DESCRIPTION),
                         levers._replace_description(SKILL))

    def test_server_instructions_target_isolated(self):
        """REQ-009: the shipped instructions and the joining space stay fixed and hashed; only the suffix moves."""
        served = f'{INSTRUCTIONS} {levers.LAB_INSTRUCTIONS_SENTENCE}'
        split = r.split_target('server-instructions', served)
        self.assertEqual((split.before, split.text, split.after),
                         (INSTRUCTIONS + ' ', levers.LAB_INSTRUCTIONS_SENTENCE, ''))
        combined = r.recombine(split, 'analyze-work answers which planned tasks may run in parallel.')
        self.assertTrue(combined.startswith(INSTRUCTIONS + ' '))
        self.assertEqual(r.split_target('server-instructions', combined).rest, split.rest)
        for raw in (INSTRUCTIONS, INSTRUCTIONS + 'x more', 'Other instructions. x'):
            with self.subTest(raw=raw):
                refused(self, 'target-source', r.split_target, 'server-instructions', raw)

    def test_split_refuses_unknown_kinds_and_ambiguous_sources(self):
        refused(self, 'target-kind', r.split_target, 'tool-description', SKILL)
        front, body = r.split_skill(SKILL)
        twice = front.replace('\n---\n', '\ndescription: again\n---\n') + body
        refused(self, 'target-source', r.split_target, 'skill-description', twice)
        with_when = front.replace('\n---\n', '\nwhen_to_use: always\n---\n') + body
        refused(self, 'target-source', r.split_target, 'skill-description', with_when)
        refused(self, 'candidate-front-matter', r.split_target, 'skill-description', '# no front matter\n')
        line = next(line for line in front.split('\n') if line.startswith('description: '))
        sources = {'none': SKILL.replace(line + '\n', ''),
                   'folded': SKILL.replace(line, 'description: >\n  folded text'),
                   'continued': SKILL.replace(line, line + '\n  continued plain'),
                   'quoted': SKILL.replace(line, 'description: "quoted text"'),
                   'carriage return': SKILL.replace(line, line + '\r')}
        for name, raw in sources.items():
            with self.subTest(source=name):
                refused(self, 'target-source', r.split_target, 'skill-description', raw)
        refused(self, 'target-source', r.split_target, 'server-instructions', INSTRUCTIONS.encode())

    def test_caps_refuse(self):
        """SC-011: one character over the cap is refused with a size code, never truncated."""
        caps = levers.HOST_CAPS['claude-code']
        split = r.split_target('skill-description', SKILL)
        limit = caps['skillDescriptionChars']
        self.assertEqual(limit, 1536)
        fits = 'Use ' + 'a' * (limit - 4)
        self.assertEqual(r.check_size('skill-description', fits), fits)
        self.assertIn('description: ' + fits + '\n', r.recombine(split, fits))
        refused(self, 'candidate-size', r.check_size, 'skill-description', fits + 'a')
        refused(self, 'candidate-size', r.recombine, split, fits + 'a')
        served = f'{INSTRUCTIONS} {levers.LAB_INSTRUCTIONS_SENTENCE}'
        instructions = r.split_target('server-instructions', served)
        room = min(caps['serverInstructionsChars'], caps['legacyServerInstructionsChars']) - len(INSTRUCTIONS) - 1
        self.assertEqual(len(r.recombine(instructions, 'b' * room)), 2048)
        refused(self, 'candidate-size', r.recombine, instructions, 'b' * (room + 1))
        refused(self, 'target-host', r.check_size, 'skill-description', fits, 'opencode')
        astral = 'Use ' + '\U0001F600' * ((limit - 4) // 2)  # code points fit; UTF-16 units reach the cap
        self.assertEqual(r.check_size('skill-description', astral), astral)
        refused(self, 'candidate-size', r.check_size, 'skill-description', astral + 'a')
        for text in ('', '   ', 'two\nlines', ' padded', '- a list', 'key: value', 'note #tag', 'ends:', 'tab\there',
                     'true', 'No', '~', 'null', '123', '1e3', '.inf', '0x1F', '2026-11-30'):
            with self.subTest(text=text):
                with self.assertRaises(s.LightningSchemaError) as caught:
                    r.recombine(split, text)
                self.assertIn(caught.exception.code, {'candidate-text', 'candidate-form'})

    def test_skill_target_unchanged(self):
        """SC-030: SPEC-072 skill configurations replay byte-identically after the target extension."""
        from scripts import spec072_development_arms as development
        from scripts import spec072_heldout as heldout
        for name, expected in SPEC072_CONFIG_DIGESTS.items():
            with self.subTest(profile=name):
                config = c.build(development.answers(name))
                self.assertEqual(config['target']['kind'], 'skill')
                self.assertEqual(c.digest(config), expected)
        self.assertEqual(c.digest(heldout.heldout_config()), SPEC072_CONFIG_DIGESTS['baseline'])
        recorded = json.loads((SPEC072_EVIDENCE / 'development-arms.json').read_text(encoding='utf-8'))
        arms = json.loads((SPEC072_EVIDENCE / 'heldout-arms.json').read_text(encoding='utf-8'))['arms']
        for name in ('apo', 'gepa'):  # the optimization arms record their seed; the baseline run has none
            run = recorded['runs'][name]
            source = run['source']
            raw = subprocess.run(['git', '-C', str(ROOT), 'show', f"{source['commit']}:{r.ORIGIN_PATH}"],
                                 capture_output=True, check=True).stdout.decode('utf-8')
            self.assertEqual(r.sha256_text(raw), source['seedSkillSha256'])
            self.assertEqual(source['seedSkillSha256'], arms['A0']['skillSha256'])
            split = r.split_target('skill', raw)
            self.assertEqual((split.before, split.text, split.after), (*r.split_skill(raw), ''))
            record, body = r.seed(raw, created_at=NOW)
            self.assertEqual((body, record.sha256), (split.text, run['seedSha256']))
            self.assertEqual(record.sha256, arms['A0']['candidateSha256'])
            self.assertEqual(record.value['frontMatterSha256'], split.rest['beforeSha256'])
            self.assertEqual(r.recombine(split, body), raw)

    def test_config_accepts_od14_kinds_in_the_gate_b_laboratory_only(self):
        """REQ-009: `target.kind` takes the OD-14 kinds, whose caps were verified for claude-code only."""
        self.assertEqual(c.FIELDS['target']['kind'][1], r.TARGET_KINDS)
        for kind in r.TARGET_KINDS[1:]:
            with self.subTest(kind=kind):
                self.assertEqual(gate_b(kind)['target']['kind'], kind)
                with self.assertRaises(c.ConfigError) as caught:
                    c.build({'target': {'kind': kind}})
                self.assertEqual(caught.exception.code, 'config-enum')
        with self.assertRaises(c.ConfigError) as caught:
            c.build({'target': {'kind': 'tool-description', 'lab': 'spec091-gate-b'}})
        self.assertEqual(caught.exception.code, 'config-enum')

    def test_skill_runs_refuse_other_target_kinds(self):
        """Fail closed: the SPEC-072 runs read the target file as a skill, so other kinds stop before any store."""
        runner.check_skill_target(c.defaults())
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp).resolve() / 'home'
            for kind in r.TARGET_KINDS[1:]:
                config = gate_b(kind)
                entries = {'run': lambda: runner.run(home, config, fake_hosts=True),
                           'run_arm': lambda: arm.run_arm(home, config, seed_run='seed', fake_hosts=True),
                           'start': lambda: algorithm.Algorithm().start(home, config, 'run-1', [])}
                for entry, call in entries.items():
                    with self.subTest(kind=kind, entry=entry), self.assertRaises(runner.RunnerError) as caught:
                        call()
                    self.assertEqual(caught.exception.code, 'target-kind-unsupported')
            self.assertFalse(home.exists())


if __name__ == '__main__':
    unittest.main()
