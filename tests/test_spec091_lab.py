# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-091 T003: the gate B laboratory profile (REQ-004, REQ-022).

No host runs: the profile, the host argv, the configuration digest and the co-installed skill install are checked
directly.
"""
import argparse
import contextlib
import copy
import dataclasses
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from agent_braid import lightning_config as config
from agent_braid import lightning_hosts as hosts
from agent_braid import lightning_runner as runner
from scripts import spec069_native_runs as driver

GATE_B = 'spec091-gate-b'
# The list the owner approved on 2026-11-29 (OD-5), as pinned in #1807.
APPROVED_PINS = [(name, 'https://github.com/obra/superpowers', '22f0b463e7a5e579904dd6211a520321035526f7',
                  f'skills/{name}', sha) for name, sha in (
    ('dispatching-parallel-agents', 'ee683f5c24609b9e9eab11fa650e0836a10b5482ae85b472a44e0be888c6cb36'),
    ('using-git-worktrees', '871e23db2b900da8ae7558adcb0354af65e48c576848c43ea6dcdc440d380821'),
    ('writing-plans', '6a58469e7fe9159368037165081a6267023921c75f785b35246cf848f8a9b709'),
    ('finishing-a-development-branch', '28387215e84a9b30a30799156916f9a751f8cd0ddaca9f7166724d0514a1c3b7'),
)]
# The sha256 of the gate B profile record (OD-5 tools and every field of the pinned skills) the owner approved; any
# change to what is measured needs a new approval (OD-5).
APPROVED_PROFILE_SHA256 = 'f1d3f45c067cc2c4bf76955a731e9f5025ee9669d6a463e92d918a94eb566f3a'
SPEC069_DEFAULT_DIGEST = '90ed543eadafc51134a024aa9fd608b108550a44a81e97448364d3f271f7b871'
# The SPEC-069 lists as they were before T003; the existing profile must not move (REQ-022).
SPEC069_BUILTIN = ['ToolSearch', 'Skill']
SPEC069_ALLOWED = ['mcp__plugin_agent-braid_agent-braid__*', 'ToolSearch', 'Skill']
SPEC069_DENIED = ['Bash', 'Edit', 'Write', 'NotebookEdit', 'WebFetch', 'WebSearch', 'Read', 'Glob', 'Grep', 'Task',
                  'Agent']


def claude(binary='/bin/claude', model=None):
    return hosts.HostConfig('claude-code', Path(binary), (), 'ANTHROPIC_API_KEY', model=model)


def argv_args(lab=None):
    ns = argparse.Namespace(max_turns=12, plugin_root_for={'claude-code': Path('/plugin')})
    if lab is not None:
        ns.lab = lab
    return ns


def write_skills(base: Path, skills, *, tamper=None) -> Path:
    """A local copy of the pinned skills whose bytes hash to their pins (one SKILL.md each), optionally tampered."""
    for skill in skills:
        directory = base / skill.name
        directory.mkdir(parents=True)
        (directory / 'SKILL.md').write_bytes(SKILL_BYTES[skill.name] + (b'x' if skill.name == tamper else b''))
    return base


def gate_b_config(**target):
    value = config.defaults()
    value['target']['lab'] = GATE_B
    value['rollout']['hosts'] = ['claude-code']
    value['target'].update(target)
    return value


# Bytes standing in for the pinned SKILL.md files, with pins computed from them (the real pins are checked against
# the profile record, not against these bytes).
SKILL_BYTES = {skill.name: f'---\nname: {skill.name}\n---\n'.encode() for skill in hosts.lab_profile(GATE_B).skills}


def local_pins():
    return tuple(hosts.PinnedSkill(s.name, s.source, s.commit, s.path,
                                   hosts.tree_sha256({'SKILL.md': SKILL_BYTES[s.name]}), s.competes)
                 for s in hosts.lab_profile(GATE_B).skills)


def gate_b_driver(tmp: Path, skills: Path, token: str) -> tuple[int, dict]:
    """A fake-host gate B run in-process, in an environment holding no provider route variable."""
    output = tmp / f'native-runs-{skills.name}.json'
    environ = {k: v for k, v in os.environ.items()
               if not k.endswith('_API_KEY') and k not in runner.ENV_DENY and k not in runner.PROVIDER_KEYS}
    environ['CLAUDE_CODE_OAUTH_TOKEN'] = token
    with patch.dict(os.environ, environ, clear=True), contextlib.redirect_stdout(io.StringIO()):
        code = driver.main(['--fake-hosts', '--output', str(output), '--lab', GATE_B, '--auth', 'token', '--hosts',
                            'claude-code', '--co-skills-dir', str(skills), '--limit-cases', '1'])
    return code, json.loads(output.read_text()) if output.exists() else {}


def gate_b_digest(value):
    """The configDigest a caller that runs the gate B laboratory computes, binding its current profile record."""
    return config.digest(value, lab_record=hosts.lab_profile(GATE_B).canonical_bytes())


class LabTests(unittest.TestCase):
    def test_competitors_present(self):  # SC-004, OD-5
        lab = hosts.lab_profile(GATE_B)
        for tool in ('Read', 'Grep', 'Glob'):
            self.assertIn(tool, lab.builtin)
            self.assertIn(tool, lab.allowed)
            self.assertNotIn(tool, lab.denied)
        self.assertEqual(lab.builtin, ('ToolSearch', 'Skill', 'Read', 'Grep', 'Glob'))
        self.assertGreaterEqual(len(lab.skills), 3)
        self.assertLessEqual(len(lab.skills), 5)
        for skill in lab.skills:
            self.assertRegex(skill.source, r'^https://github\.com/[\w.-]+/[\w.-]+$')
            self.assertRegex(skill.commit, r'^[0-9a-f]{40}$')
            self.assertRegex(skill.sha256, r'^[0-9a-f]{64}$')
            self.assertTrue(skill.path.startswith('skills/') and skill.competes)
        argv = driver.prompt_argv(claude(), 'p', argv_args(GATE_B))
        self.assertEqual(argv[argv.index('--tools') + 1], 'ToolSearch,Skill,Read,Grep,Glob')
        # both the OD-5 tools and the pinned skills are in configDigest
        value = gate_b_config()
        plain = hashlib.sha256(config.to_bytes(config.validate(value))).hexdigest()
        self.assertNotEqual(gate_b_digest(value), plain)
        self.assertEqual(gate_b_digest(value),
                         hashlib.sha256(config.to_bytes(config.validate(value)) + lab.canonical_bytes()).hexdigest())
        before = gate_b_digest(value)
        for change in ({'builtin': (*lab.builtin, 'Agent')}, {'skills': lab.skills[:-1]},
                       {'skills': (dataclasses.replace(lab.skills[0], sha256='0' * 64), *lab.skills[1:])}):
            with self.subTest(change=sorted(change)), \
                    patch.object(hosts, 'lab_profile', lambda name, p=dataclasses.replace(lab, **change): p):
                self.assertNotEqual(gate_b_digest(value), before)
        # the owner's approval of the list changes no digest
        with patch.object(hosts, 'GATE_B_APPROVAL', '2026-12-01 owner'):
            self.assertEqual(gate_b_digest(value), before)
            self.assertEqual(hosts.lab_profile(GATE_B).approval, '2026-12-01 owner')
        for bad in ('yes', '2026-12-01', 42):
            with self.subTest(approval=bad), patch.object(hosts, 'GATE_B_APPROVAL', bad), \
                    self.assertRaises(hosts.LabError) as caught:
                hosts.lab_profile(GATE_B)
            self.assertEqual(caught.exception.code, 'lab-approval-invalid')

    def test_spec069_profile_unchanged(self):  # REQ-022: existing profiles are byte-unchanged
        self.assertEqual((hosts.CLAUDE_BUILTIN, hosts.CLAUDE_ALLOWED, hosts.CLAUDE_DENIED),
                         (SPEC069_BUILTIN, SPEC069_ALLOWED, SPEC069_DENIED))
        expected = ['/bin/claude', '-p', 'p', '--output-format', 'stream-json', '--verbose', '--max-turns', '12',
                    '--no-session-persistence', '--plugin-dir', '/plugin', '--tools', 'ToolSearch,Skill',
                    '--allowedTools', *SPEC069_ALLOWED, '--disallowedTools', *SPEC069_DENIED]
        self.assertEqual(driver.prompt_argv(claude(), 'p', argv_args()), expected)  # the runner's namespace: no lab
        self.assertEqual(driver.prompt_argv(claude(), 'p', argv_args('spec069')), expected)
        self.assertEqual(config.digest(config.defaults()), SPEC069_DEFAULT_DIGEST)  # the digest before T003

    def test_containment_kept(self):  # SC-023, REQ-022
        lab = hosts.lab_profile(GATE_B)
        for tool in ('Bash', 'Edit', 'Write', 'NotebookEdit', 'WebFetch', 'WebSearch', 'Task', 'Agent'):
            self.assertIn(tool, lab.denied)
            self.assertNotIn(tool, lab.builtin)
            self.assertNotIn(tool, lab.allowed)
        for tool in ('Bash', 'WebFetch', 'Edit', 'Agent'):
            with self.subTest(tool=tool), self.assertRaises(hosts.LabError) as caught:
                hosts.build_lab(GATE_B, tools=('Read', 'Grep', 'Glob', tool), skills=lab.skills, approval=None)
            self.assertEqual(caught.exception.code, 'tool-outside-od5')
        # the gate B laboratory is Claude Code only, in the configuration as in the driver
        value = gate_b_config()
        value['rollout']['hosts'] = ['claude-code', 'opencode']
        with self.assertRaises(config.ConfigError) as caught:
            config.validate(value)
        self.assertEqual(caught.exception.code, 'config-enum')
        # Read, Grep and Glob reach the filesystem: every checkout's specs/ and the home credential stores are denied
        home = Path('/Users/someone')
        protected = driver.lab_protected(argv_args(GATE_B), [], home)
        self.assertIn(driver.ROOT / 'specs', protected)
        common = Path(subprocess.run(['git', '-C', str(driver.ROOT), 'rev-parse', '--path-format=absolute',
                                      '--git-common-dir'], capture_output=True, text=True).stdout.strip()).parent
        self.assertIn(common / 'specs', protected)  # the main checkout, when this one is a worktree
        for name in ('.config/gh', '.azure', '.kube', '.docker', '.npmrc', 'Documents'):
            self.assertIn(home / name, protected)
        self.assertEqual(driver.lab_protected(argv_args(), [], home), [])
        # an OD-5 tool call is a recorded competitor, never a denied-tool violation; Bash stays denied
        lab_args = argv_args(GATE_B)
        for tool, expected in (('Read', 'competitor'), ('Grep', 'competitor'), ('Glob', 'competitor'),
                               ('Bash', 'denied'), ('WebFetch', 'denied')):
            call = hosts.ToolCall(tool, {}, None, False)
            with self.subTest(tool=tool):
                self.assertEqual(driver.tool_class('claude-code', call, driver.lab_of(lab_args)), expected)
                self.assertEqual(driver.tool_class('claude-code', call, driver.lab_of(argv_args())),
                                 'denied')  # the SPEC-069 laboratory is unchanged
        # gate B evidence is SPEC-091's, never written into SPEC-069's evidence by default
        ns = argparse.Namespace(lab=GATE_B, arm='final', fake_hosts=True)
        self.assertEqual(driver.default_output(ns, 'native-runs'),
                         driver.ROOT / 'specs/091-invocation-gate/evidence/native-runs-gate-b-final-fake.json')
        ns.lab = 'spec069'
        self.assertEqual(driver.default_output(ns, 'native-runs'),
                         driver.SPEC_DIR / 'evidence/native-runs-final-fake.json')
        with self.assertRaises(hosts.LabError):
            hosts.lab_profile('spec091-gate-c')

    def test_runner_never_runs_gate_b_under_spec069_tools(self):  # the runner passes no laboratory to its driver
        with self.assertRaises(config.ConfigError) as caught:
            config.digest(gate_b_config())
        self.assertEqual(caught.exception.code, 'lab-runner-unsupported')
        for record in (hosts.lab_profile('spec069').canonical_bytes(), b'not json', b'[]'):
            with self.subTest(record=record[:12]), self.assertRaises(config.ConfigError) as caught:
                config.digest(gate_b_config(), lab_record=record)
            self.assertEqual(caught.exception.code, 'lab-record-mismatch')
        cfg = config.build({'target': {'lab': GATE_B}, 'rollout': {'repetitions': 1, 'hosts': ['claude-code']},
                            'optimizer': {'host': 'claude-code'}})
        with tempfile.TemporaryDirectory() as tmp, self.assertRaises(config.ConfigError) as caught:
            runner.run(Path(tmp), cfg, fake_hosts=True)
        self.assertEqual(caught.exception.code, 'lab-runner-unsupported')

    def test_pinned_skills_install_only_verified_bytes(self):  # SC-004: the pinned set, never a guess
        pins = local_pins()
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            profile_root = base / 'profile'
            target = profile_root / 'claude-config' / 'skills'
            source = write_skills(base / 'source', pins)
            installed = hosts.install_skills(target, source, pins, profile_root)
            self.assertEqual([entry['name'] for entry in installed], [p.name for p in pins])
            for pin in pins:
                self.assertEqual((target / pin.name / 'SKILL.md').read_bytes(), SKILL_BYTES[pin.name])
            for name, setup in {
                'tampered': lambda b: write_skills(b, pins, tamper=pins[0].name),
                'missing': lambda b: write_skills(b, pins[1:]),
                'extra-file': lambda b: (write_skills(b, pins), (b / pins[0].name / 'run.sh').write_text('x'))[0],
                'symlink': lambda b: (write_skills(b, pins[1:]), (b / pins[0].name).symlink_to(source / pins[0].name))[0],
                'file-symlink': lambda b: (write_skills(b, pins), (b / pins[0].name / 'SKILL.md').unlink(),
                                           (b / pins[0].name / 'SKILL.md').symlink_to(
                                               source / pins[0].name / 'SKILL.md'))[0],
            }.items():
                with self.subTest(name), tempfile.TemporaryDirectory() as other:
                    bad = setup(Path(other) / 'source')
                    fresh = Path(other) / 'profile'
                    with self.assertRaises(hosts.LabError) as caught:
                        hosts.install_skills(fresh / 'skills', bad, pins, fresh)
                    self.assertEqual(caught.exception.code, 'skill-pin-mismatch')
                    self.assertFalse((fresh / 'skills').exists())
            with self.assertRaises(hosts.LabError) as caught:  # never outside the disposable profile
                hosts.install_skills(base / 'elsewhere' / 'skills', source, pins, profile_root)
            self.assertEqual(caught.exception.code, 'skill-target-outside-profile')

    def test_fake_gate_b_run_installs_the_pinned_skills(self):  # SC-004 end to end on the fake hosts
        from tests.test_spec069_native_runs import OAUTH_TOKEN
        pins = local_pins()
        with tempfile.TemporaryDirectory() as tmp, patch.object(hosts, 'GATE_B_SKILLS', pins):
            source = write_skills(Path(tmp) / 'skills', pins)
            code, evidence = gate_b_driver(Path(tmp), source, OAUTH_TOKEN)
            self.assertEqual(code, 0, evidence.get('stopped'))
            host = evidence['hosts']['claude-code']
            self.assertEqual(host['status'], 'ran')
            self.assertEqual([s['name'] for s in host['labProfile']['coInstalledSkills']], [p.name for p in pins])
            self.assertEqual(host['labProfile']['sha256'], hosts.lab_profile(GATE_B).sha256)
            self.assertEqual(host['allowlist'], list(hosts.lab_profile(GATE_B).allowed))
            self.assertEqual((evidence['lab']['name'], evidence['gate']), (GATE_B, None))
            self.assertIn('specs', [d['path'].rsplit('/', 1)[-1] for d in host['probe']['deniedPaths']])
            self.assertEqual(host['competitorToolCalls'], 0)
            self.assertEqual(evidence['task'], 'SPEC-091 T003 gate B laboratory')
            self.assertEqual(evidence['labApproval'], hosts.GATE_B_APPROVAL)
            # the host environment as built is gated too: a route variable that reached it stops the run
            built = driver.build_host_env
            with patch.object(driver, 'build_host_env',
                              lambda *a, **k: {**built(*a, **k), 'ANTHROPIC_BASE_URL': 'https://proxy'}):
                code, evidence = gate_b_driver(Path(tmp), source, OAUTH_TOKEN)
            self.assertNotEqual(code, 0)
            self.assertIn('route variables are present: ANTHROPIC_BASE_URL', evidence.get('stopped', ''))
            code, evidence = gate_b_driver(Path(tmp), Path(tmp) / 'absent', OAUTH_TOKEN)
            self.assertNotEqual(code, 0)
            self.assertIn('skill-pin-mismatch', evidence.get('stopped', '') + json.dumps(evidence['hosts']))

    def test_profile_record_is_canonical(self):
        lab = hosts.lab_profile(GATE_B)
        record = lab.record()
        self.assertEqual(record['name'], GATE_B)
        self.assertEqual(json.loads(lab.canonical_bytes()), record)
        self.assertEqual(lab.sha256, hashlib.sha256(lab.canonical_bytes()).hexdigest())
        self.assertNotIn('approval', record)  # the approval is not part of what is measured
        self.assertEqual(copy.deepcopy(record), hosts.lab_profile(GATE_B).record())

    def test_owner_approved_exactly_the_pinned_list(self):  # OD-5, owner answer of 2026-11-29
        lab = hosts.lab_profile(GATE_B)
        self.assertRegex(lab.approval, r'^2026-11-29 owner approved OD-5: ')
        self.assertIn('22f0b463e7a5e579904dd6211a520321035526f7', lab.approval)
        self.assertIn('"Las 4 propuestas (Recomendado)"', lab.approval)
        # the approval covers these four pins only: changing one needs a new approval, not an edit of this list
        self.assertEqual([(s.name, s.source, s.commit, s.path, s.sha256) for s in lab.skills], APPROVED_PINS)
        self.assertEqual(lab.sha256, APPROVED_PROFILE_SHA256)  # tools and skill records as approved, `competes` included


if __name__ == '__main__':
    unittest.main()
