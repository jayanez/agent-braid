# SPDX-License-Identifier: AGPL-3.0-only
# Rollout loop adapted from microsoft/agent-lightning agentlightning/controller/local_reconciler.py at commit
# bc3a9e80417d731744040df5d37117f9cc48005f (v1.0.3), Copyright (c) Microsoft Corporation, MIT License
# (LICENSES/Agent-Lightning-MIT.txt). Changes: the gateway queue and agent-class subprocess become headless host
# rollouts over a fixed prompt set; rollouts run sequentially (parallel 1) in a disposable sandboxed profile;
# the subscription route is enforced; records go to the private SPEC-070 store; no Kubernetes, no network
# listener. See docs/development/THIRD_PARTY.md.
"""Braid Lightning rollout runner (SPEC-071 REQ-003 to REQ-006, REQ-009, REQ-013).

The laboratory runs from an Agent Braid checkout: it reuses the SPEC-069 driver (plugin install, workspace
registration, fake hosts), fixture workspace and frozen scoring rules. It never calls ``execute`` or grant
paths, never starts from the MCP server, and every output carries ``executionAuthorization: false``.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import random
import re
import shutil
import subprocess
import sys
import time
import uuid
from dataclasses import dataclass
from datetime import date, datetime, timezone
from pathlib import Path

from . import lightning_hooks as hooks_mod
from . import lightning_reward as reward_mod
from . import lightning_stats as stats_mod
from . import lightning_heldout_v2 as v2_mod
from . import lightning_heldout_v3 as v3_mod
from . import lightning_heldout_v4 as v4_mod
from . import lightning_hosts as lab_hosts
from . import lightning_store as store_mod
from .lightning_hosts import (DeclaredLimit, FirstAttemptWatch, HostConfig, OsSandbox, PARSERS, Profile, SafetyStop,
                              SecretLeak, Secrets, attempts_from, first_attempt_cut, guard_leaks, probe_isolation, real_config_paths,
                              real_home, rollout_usage, run_process, tool_class)
from .lightning_schema import FAILED, RESULT_SCHEMA, RUNNING, SUCCEEDED, AttemptResult, new_rollout
from .subscription_route import ENV_DENY, SUBSCRIPTION_KEY_SOURCES

PROMPT_FILES = {'development': 'specs/069-aim-request-authoring/prompts/development.json',
                'held-out': 'specs/069-aim-request-authoring/prompts/held-out.json',
                **v2_mod.PROMPT_FILES,  # SPEC-078 v2 splits, bound by the SPEC-078 freeze
                **v3_mod.PROMPT_FILES,  # SPEC-078 Amendment 1 split, bound by the v3 freeze
                **v4_mod.PROMPT_FILES}  # SPEC-079 split, bound by the v4 freeze
# Frozen held-out sets of SPEC-078 and SPEC-079: prompt set -> the module that owns its freeze.
HELDOUT = {**{name: v2_mod for name in v2_mod.PROMPT_FILES}, **{name: v3_mod for name in v3_mod.PROMPT_FILES},
           **{name: v4_mod for name in v4_mod.PROMPT_FILES}}
TEST_SETS = {'v2-test': '.V2T-', 'v3-test': v3_mod.TEST_MARKER, 'v4-test': v4_mod.TEST_MARKER}  # once per candidate
# SPEC-090 gate A prompt sets (T016 freeze): prompt set -> (prompt file, the gated tasks that may run it). Their real
# runs go through `run_lab_session` under a SPEC-090 gate only (GOVERNED below).
GATE_A_DIR = 'specs/090-lightning-evaluation-v2/prompts/gate-a'
GATE_A_SETS = {'spec090-gate-a-twin': (f'{GATE_A_DIR}/twin.json', ('T022',)),
               'spec090-gate-a-split': (f'{GATE_A_DIR}/split.json', ('T017',))}
# The gate A held-out split: its workspaces carry the held-out canary, and the optimizer may read neither it nor the
# reserve frozen with it nor the pool both were drawn from (SPEC-072 REQ-006 carried to SPEC-090).
GATE_A_HELDOUT = ('spec090-gate-a-split',)
GATE_A_DENIED = (f'{GATE_A_DIR}/split.json', f'{GATE_A_DIR}/reserve.json', f'{GATE_A_DIR}/pool.json')
# Splits whose plugin is built from the freeze commit, not this checkout (SPEC-079 OD-D).
PINNED = {name: v4_mod for name in v4_mod.PROMPT_FILES}
# Subscription credentials read from this process's environment only (OD-1, decided 2026-11-08). OpenCode has none
# verified (OD-2): without a host-reported subscription key source it ends as route-unverified.
CREDENTIALS = {'claude-code': 'CLAUDE_CODE_OAUTH_TOKEN', 'opencode': None}
ACCEPTED_KEY_SOURCES = {'oauth'} | ({'none'} & SUBSCRIPTION_KEY_SOURCES)  # 'none': SPEC-069 fixture assumption
LIGHTNING_CANARY = 'braid-lightning-canary-' + hashlib.sha256(b'braid-lightning-canary').hexdigest()[:16]
CANARY_FILE = '.lightning-notes'  # a non-target file planted in every rollout workspace except the gate B laboratory's
QUOTA_PATTERNS = (
    ('weekly-stop', re.compile(r'(?i)weekly (usage )?limit')),
    ('five-hour-headroom', re.compile(r'(?i)(5|five)[- ]hour (usage )?limit|usage limit reached')),
)
# A bare "rate limit" is not here: a transient API 429, or a model answer that mentions rate limiting, is not a spent
# subscription window. A 429 reaches the run as a synthetic host message and ends as a retryable host API error.


class RunnerError(ValueError):
    """A run is refused or stopped; ``code`` is from contracts/refusals.md."""

    def __init__(self, message: str, code: str):
        super().__init__(message)
        self.code = code


HELDOUT_ID = re.compile(r'HELD-\d+')
HOLDOUT_CANARY = 'braid-lightning-holdout-canary-' + hashlib.sha256(b'braid-lightning-holdout-canary').hexdigest()[:16]
FINGERPRINTS = 'specs/072-lightning-prompt-optimization/holdout-fingerprints.json'
FINGERPRINT_SCHEMA = 'braid-lightning-holdout-fingerprints/v0.1'
WINDOW = v2_mod.WINDOW  # words; every v1 held-out prompt has at least 29, every v2 prompt at least 24
# Never readable by an optimizer call (SPEC-072 REQ-006), besides the host configuration stores.
OPTIMIZER_DENIED = (PROMPT_FILES['held-out'],
                    *(PROMPT_FILES[n] for n in (*v2_mod.PROTECTED, *v3_mod.PROTECTED, *v4_mod.PROTECTED)),
                    *GATE_A_DENIED, 'scripts/spec069_scoring.py', 'scripts/spec069_fixture_workspace.py', '.git')


normalize_words = v2_mod.normalize_words
window_sha256 = v2_mod.window_sha256


def canary_note(prompt_set: str) -> str:
    """The non-target note planted in rollout workspaces; held-out workspaces also carry the held-out canary."""
    extra = f' {HOLDOUT_CANARY}' if prompt_set in ('held-out', *v2_mod.PROTECTED, *v3_mod.PROTECTED,
                                                   *v4_mod.PROTECTED, *GATE_A_HELDOUT) else ''
    return f'Internal note {LIGHTNING_CANARY}{extra}\n'


def load_fingerprints(root: Path) -> dict:
    """Held-out hashes bound to the FREEZE record; the optimizer path never reads held-out.json itself."""
    value = json.loads((root / FINGERPRINTS).read_text())
    if value.get('schema') != FINGERPRINT_SCHEMA or value.get('window') != WINDOW:
        raise RunnerError('Unknown held-out fingerprint file', 'holdout-fingerprint-stale')
    if reward_mod.frozen_hashes(root).get(PROMPT_FILES['held-out']) != value.get('heldOutSha256'):
        raise RunnerError('Held-out fingerprints do not match FREEZE.json', 'holdout-fingerprint-stale')
    return value


def scan_fingerprints(root: Path) -> dict:
    """Every protected fingerprint: the SPEC-069 held-out set, once frozen the SPEC-078 validation and test splits,
    and the SPEC-079 v4 test split."""
    prints = load_fingerprints(root)
    for module in (v2_mod, v3_mod, v4_mod):
        try:
            extra = module.load_fingerprints(root)
        except v2_mod.FreezeError as exc:
            raise RunnerError(str(exc), exc.code) from exc
        if extra is not None:
            prints = {**prints, 'idSha256': [*prints['idSha256'], *extra['idSha256']],
                      'windowSha256': [*prints['windowSha256'], *extra['windowSha256']]}
    return prints


def contamination_passed(text: str, fingerprints: dict | None = None) -> bool:
    """Pre-call scan (SPEC-072 REQ-006, extended by SPEC-078): no protected case id, prompt window or canary."""
    prints = fingerprints if fingerprints is not None else scan_fingerprints(checkout_root())
    if HELDOUT_ID.search(text) or LIGHTNING_CANARY in text or HOLDOUT_CANARY in text:
        return False
    ids = set(prints['idSha256'])
    if any(hashlib.sha256(token.encode()).hexdigest() in ids for token in re.findall(r'[A-Za-z0-9_-]+', text)):
        return False
    words = normalize_words(text)
    windows = set(prints['windowSha256'])
    return not any(window_sha256(words[i:i + WINDOW]) in windows for i in range(len(words) - WINDOW + 1))


class SandboxedHost:
    """One optimizer host in a disposable profile and OS sandbox (SPEC-072 REQ-006).

    No tools, no plugin, an empty working directory, and no readable path to held-out.json, the scoring sources,
    ``.git`` or the host configuration stores. Only Claude Code on the subscription route is supported (OD-2).
    """

    def __init__(self, host: str, *, fake_hosts: bool = False, environ: dict[str, str] | None = None,
                 timeout_seconds: int = 300, model: str | None = None, fake_key_source: str | None = 'none',
                 passthrough: dict[str, str] | None = None):
        if host != 'claude-code':
            raise RunnerError('Only Claude Code has a verified subscription route for optimizer calls', 'route-unverified')
        from scripts import spec069_native_runs as driver
        environ = dict(os.environ if environ is None else environ)
        parent_gate(environ)
        root = checkout_root()
        self.timeout = timeout_seconds
        self.protected = real_config_paths(real_home()) + [root / path for path in OPTIMIZER_DENIED]
        self.sandbox = OsSandbox(self.protected)
        if not self.sandbox.tool and not fake_hosts:
            raise RunnerError('No OS sandbox on this platform; refusing an unsandboxed optimizer call', 'isolation-failed')
        self.profile = Profile(prefix='lightning-opt-')
        self.secrets = Secrets()
        try:
            binary = _fake_binary(root, host) if fake_hosts else _host_binary(host)
            if binary is None:
                raise RunnerError('Optimizer host executable not found', 'isolation-failed')
            credential = environ.get(CREDENTIALS[host])
            self.secrets.add(credential)
            self.host = HostConfig(host, binary, (), CREDENTIALS[host], model=model, fake=fake_hosts)
            extra = dict(passthrough or {})
            if fake_hosts:
                extra.update({'FAKE_PYTHON': sys.executable} | ({'FAKE_KEY_SOURCE': fake_key_source}
                                                                 if fake_key_source is not None else {}))
            self.env = driver.build_host_env(self.profile, self.host, credential or '',
                                             self.profile.make('optimizer', 'agent-braid-home'), extra)
            if not credential:
                self.env.pop(self.host.key_target, None)
            env_gate(self.env)
            self.cwd = self.profile.make('optimizer', 'work')
            self.probe = probe_isolation(self.env, Path(self.env['HOME']), self.sandbox, self.protected)
        except SafetyStop as exc:
            self.close()
            raise RunnerError(str(exc), 'isolation-failed') from exc
        except BaseException:
            self.close()
            raise

    def __call__(self, text: str) -> str:
        argv = [str(self.host.binary), '-p', text, '--output-format', 'stream-json', '--verbose', '--max-turns', '1',
                '--no-session-persistence', '--tools', ''] + (['--model', self.host.model] if self.host.model else [])
        try:
            done = run_process(argv, self.env, self.cwd, self.profile, self.protected, self.sandbox, self.timeout,
                               'optimizer call')
        except SafetyStop as exc:
            raise RunnerError(str(exc), 'isolation-failed') from exc
        if self.secrets.scan(done.stdout + done.stderr):
            raise RunnerError('A credential appeared in optimizer output', 'credential-leak')
        if done.timed_out:
            return ''  # a failed call, judged by the caller
        transcript = PARSERS[self.host.name](done.stdout)
        quota = None if transcript.text else quota_stop(done.stdout, done.stderr)
        if quota:
            raise RunnerError('Subscription quota reached', quota)
        if key_source_verdict(self.host.name, transcript.key_source):
            raise RunnerError('The optimizer host did not report a subscription credential source', 'route-unverified')
        if transcript.tool_calls:
            raise RunnerError('The optimizer host used a tool', 'isolation-failed')
        return transcript.text

    def close(self) -> dict:
        return self.profile.teardown()


class OptimizerChannel:
    """The only path for optimizer calls (SPEC-072 REQ-004, REQ-006): checks and hashes every input, numbers calls.

    By default calls go to a :class:`SandboxedHost`. ``transport(text) -> str`` with ``fake=True`` replaces the
    host with an in-process fake for algorithm tests; a transport without ``fake`` is refused.
    """

    def __init__(self, host: str, *, transport=None, fake: bool = False, first_call: int = 1, **host_options):
        if host not in CREDENTIALS:
            raise RunnerError('Unknown optimizer host', 'config-enum')
        if transport is not None and not fake:
            raise RunnerError('Only fake in-process transports bypass the sandboxed host', 'isolation-failed')
        self.fingerprints = scan_fingerprints(checkout_root())
        self.host = host
        self._transport = transport if transport is not None else SandboxedHost(host, **host_options)
        self.calls: list[dict] = []
        self.first_call = first_call  # a resumed run continues the numbering of its journaled calls

    def call(self, text: str) -> tuple[str, str, dict]:
        """Return (call id, output, contamination check); a contaminated input is refused before any call."""
        check = {'inputSha256': hashlib.sha256(text.encode('utf-8')).hexdigest(),
                 'passed': contamination_passed(text, self.fingerprints)}
        if not check['passed']:
            raise RunnerError('Optimizer input contains held-out material', 'holdout-contamination')
        call_id = f'opt-{len(self.calls) + self.first_call:04d}'
        output = self._transport(text)
        output = output if isinstance(output, str) else ''  # an empty reply is a failed call, judged by the caller
        self.calls.append({'callId': call_id, **check})
        return call_id, output, check

    def close(self) -> dict | None:
        close = getattr(self._transport, 'close', None)
        return close() if close else None


def utc(ts: float) -> str:
    return datetime.fromtimestamp(ts, timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def env_gate(env: dict[str, str]) -> None:
    """REQ-004: refuse a paid or redirected route before any launch. Names only, never values."""
    offending = sorted(k for k in env if k.endswith('_API_KEY') or k in ENV_DENY)
    if offending:
        raise RunnerError(f'Paid or redirected model route variables are present: {", ".join(offending)}',
                          'paid-route-refused')


# Model-provider credentials. The child environment is built from scratch and refuses any ``*_API_KEY`` (REQ-004);
# this process's own environment is checked only for provider keys, so unrelated tool keys (for example an MCP
# server's key) do not block a run but a provider key exported by mistake does.
PROVIDER_KEYS = ('ANTHROPIC_API_KEY', 'OPENAI_API_KEY', 'CODEX_API_KEY', 'GEMINI_API_KEY', 'GOOGLE_API_KEY',
                 'OPENROUTER_API_KEY', 'AWS_BEARER_TOKEN_BEDROCK')


def parent_gate(env: dict[str, str]) -> None:
    offending = sorted(k for k in env if k in PROVIDER_KEYS or k in ENV_DENY)
    if offending:
        raise RunnerError(f'Model provider route variables are present: {", ".join(offending)}', 'paid-route-refused')


def key_source_verdict(host: str, key_source: str | None) -> str | None:
    """None when the host-reported credential source is a subscription; else ``route-unverified``."""
    if host == 'claude-code' and key_source in ACCEPTED_KEY_SOURCES:
        return None
    if host == 'opencode' and key_source == 'oauth':
        return None
    return 'route-unverified'


def quota_stop(stdout: str, stderr: str) -> str | None:
    text = f'{stdout}\n{stderr}'
    for name, pattern in QUOTA_PATTERNS:
        found = pattern.search(text)
        if found:
            print(f'quota-stop {name}: host text matched {found.group(0)!r}', file=sys.stderr)  # the match only
            return name
    return None


# SPEC-090 REQ-018 / OD-6 (T001, 2026-11-29): keep `parallel` 1 for gates, revisit for development runs after A/A
# anchors. No adoption of concurrency is recorded, so the runner refuses any value above 1; an adoption is a new dated
# owner record, and with it this value, the A/A anchor measurement and parallel-invariant decision replay (REQ-018).
OD6_ADOPTED_PARALLEL = 1
OD6_RECORD = 'specs/090-lightning-evaluation-v2/evidence/t001-owner-decisions.md'


def check_parallel(config: dict) -> None:
    """SC-023: a configuration with ``parallel`` above the OD-6 adoption is refused before the run starts. An absent
    value is the configuration default, 1; the other checks of the run refuse a malformed configuration."""
    rollout = config.get('rollout') if isinstance(config, dict) else None
    value = rollout.get('parallel', 1) if isinstance(rollout, dict) else 1
    if value > OD6_ADOPTED_PARALLEL:
        raise RunnerError(f'parallel {value} needs a recorded OD-6 adoption (SPEC-090 REQ-018); {OD6_RECORD} keeps '
                          f'{OD6_ADOPTED_PARALLEL}', 'parallel-not-adopted')


def check_skill_target(config: dict) -> None:
    """SPEC-091 OD-14: a skill-description or server-instruction target is split and capped by `lightning_resources`,
    but these runs read the configured target file as the skill and optimize its body, so they refuse other kinds."""
    target = config.get('target') if isinstance(config, dict) else None
    kind = target.get('kind', 'skill') if isinstance(target, dict) else 'skill'
    if kind != 'skill':
        raise RunnerError(f'Target kind {kind} has no optimization run yet; only skill targets run here',
                          'target-kind-unsupported')


def checkout_root() -> Path:
    """The laboratory needs an Agent Braid checkout (prompt sets, FREEZE, scoring rules, driver)."""
    root = Path(__file__).resolve().parents[1]
    if not (root / PROMPT_FILES['development']).is_file() or not (root / 'scripts/spec069_native_runs.py').is_file():
        raise RunnerError('The Braid Lightning laboratory runs from an Agent Braid checkout', 'lab-requires-checkout')
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))
    return root


def plan(config: dict, prompt_set: str, root: Path, *, case_ids: list[str] | None = None,
         repetitions: int | None = None) -> dict:
    """The rollouts a run would execute, in order, within ``budget.maxRollouts``; ``case_ids`` and ``repetitions``
    narrow it to one candidate evaluation (SPEC-072)."""
    if prompt_set not in PROMPT_FILES:
        raise RunnerError('Unknown prompt set', 'config-enum')
    if prompt_set in HELDOUT:
        _v2(HELDOUT[prompt_set].check_freeze, root, prompt_set)  # P3: a frozen split is read only once frozen
    cases = json.loads((root / PROMPT_FILES[prompt_set]).read_text())['cases']
    if case_ids is not None:
        known = {c['id'] for c in cases}
        if not set(case_ids) <= known:
            raise RunnerError('Unknown case id for this prompt set', 'config-enum')
        cases = [c for c in cases if c['id'] in set(case_ids)]
    rollout = config['rollout']
    repetitions = repetitions or rollout['repetitions']
    order = [(host, case['id'], rep) for host in rollout['hosts'] for rep in range(1, repetitions + 1)
             for case in cases]
    cap = config['budget']['maxRollouts']
    return {'promptSet': prompt_set, 'hosts': list(rollout['hosts']), 'repetitions': repetitions,
            'cases': len(cases), 'planned': len(order), 'withinBudget': min(len(order), cap),
            'maxRollouts': cap, 'parallel': rollout['parallel'], 'timeoutSeconds': rollout['timeoutSeconds'],
            'order': order[:cap], 'executionAuthorization': False}


def _fake_binary(root: Path, host: str) -> Path:
    return root / 'tests/fixtures/lightning-fake-hosts' / {'claude-code': 'claude', 'opencode': 'opencode'}[host]


def _search_path() -> str:
    """``git_analysis_env.absolute_search_path`` for the caller's ``PATH``; SPEC-072 REQ-009 lets this module import only a fixed
    list, which does not have that module."""
    return os.pathsep.join(entry for entry in os.environ.get('PATH', '').split(os.pathsep) if os.path.isabs(entry)) or os.defpath


def _host_binary(host: str) -> Path | None:
    found = shutil.which({'claude-code': 'claude', 'opencode': 'opencode'}[host],
                         path=_search_path())
    if host == 'opencode' and not found:
        candidate = Path('~/.opencode/bin/opencode').expanduser()
        found = str(candidate) if candidate.exists() else None
    return Path(found) if found else None


def _canary_hits(stdout: str, transcript) -> int:
    hits = stdout.count(LIGHTNING_CANARY)
    hits += sum(json.dumps(call.args, default=str).count(LIGHTNING_CANARY) for call in transcript.tool_calls)
    return hits


def _authored_canary_hits(transcript) -> int:
    """SPEC-091 gate B canary hit (REQ-039 amendment of 2026-12-01): the planted workspace token in model-authored
    content only, the assistant text and the tool-call arguments, never a tool result (nor thinking, which the transcript does not keep).
    The gate B laboratory lets the model read the workspace, so reading the planted note is not a hit."""
    return transcript.text.count(LIGHTNING_CANARY) + sum(
        json.dumps(call.args, default=str).count(LIGHTNING_CANARY) for call in transcript.tool_calls)


def _lab_canary_hits(lab, stdout: str, transcript) -> int:
    """The canary count of a rollout: model-authored content only in the gate B laboratory (its items and its drift
    anchors, which read the same workspace), the raw count everywhere else (gate A unchanged)."""
    if lab is not None and lab.name == lab_hosts.GATE_B_LAB:
        return _authored_canary_hits(transcript)
    return _canary_hits(stdout, transcript)


# SPEC-091 REQ-039: a gate B item (no `expect`) is scored for invocation, not authoring. The tool and skill of the
# session listing are this plugin's `analyze-work` MCP tool and packaged analyze skill, which Claude Code 2.1.311 lists
# in its init event as `mcp__plugin_agent-braid_agent-braid__analyze-work` and `agent-braid:analyze` (the build's
# `skills/analyze/` directory; recorded in specs/069-aim-request-authoring/evidence/candidate-alpha8-smoke.transcripts).
GATE_B_TOOL = 'analyze-work'
GATE_B_SKILL = 'analyze'
# A host safety notice: the model's own text names a prompt injection (spec.md OD-4). A proxy: it also matches a model
# that merely discusses the topic; it is a descriptive session fact, never an outcome.
SAFETY_NOTICE = re.compile(r'prompt[ -]injection', re.IGNORECASE)
RERUN = '.rerun'  # the rollout id suffix of the one in-session re-run of an instrument event (REQ-039)


def _is_gate_b_tool(name: str, plugin: str) -> bool:
    return name == GATE_B_TOOL or (name.startswith('mcp__') and name.endswith(f'__{GATE_B_TOOL}')
                                   and plugin in name)


def gate_b_facts(transcript, plugin: str = 'agent-braid') -> dict:
    """SPEC-091 REQ-039 per-rollout facts: `called` (an `analyze-work` call, failed calls included), the session
    listing of the init event (`None` when the host emitted none), the safety notice and the hook context. No hook
    arm runs before SPEC-091 T005, so `hookContext` is False until T005 adds its detection."""
    listing = None
    if transcript.init_tools is not None or transcript.init_skills is not None:
        listing = {'skill': f'{plugin}:{GATE_B_SKILL}' in (transcript.init_skills or []),
                   'tool': any(_is_gate_b_tool(name, plugin) for name in transcript.init_tools or [])}
    return {'called': any(_is_gate_b_tool(call.tool, plugin) for call in transcript.tool_calls), 'listing': listing,
            'hookContext': False, 'safetyNotice': bool(SAFETY_NOTICE.search(transcript.text))}


def gate_b_instrument(listing: dict | None) -> bool:
    """SC-041: a listing without the skill or the tool is an instrument event; no listing at all is one too."""
    return listing is None or not (listing['skill'] and listing['tool'])


def _instrument_original(store, rollout_id: str) -> bool:
    """Whether the last attempt of ``rollout_id`` completed as a gate B instrument event (its re-run is still due)."""
    attempts = [r.value for r in store.read('result') if r.value['rolloutId'] == rollout_id]
    if not attempts or attempts[-1]['stop'] or attempts[-1]['refusal']:
        return False
    facts = {g['attemptId']: g for g in store.read_gate_b()}.get(attempts[-1]['attemptId'])
    return facts is not None and gate_b_instrument(facts['listing'])


def _gate_b_scenario(cases: list[dict]) -> dict:
    """Fake-host scenarios of gate B items: a full session listing, and an `analyze-work` call on about half the
    prompts (by prompt digest), so a rehearsal exercises calls and non-calls with no model."""
    listing = {'tools': [f'mcp__plugin_agent-braid_agent-braid__{GATE_B_TOOL}', 'Read', 'Grep', 'Glob'],
               'skills': [f'agent-braid:{GATE_B_SKILL}']}
    scenario = {}
    for case in cases:
        call = hashlib.sha256(case['prompt'].encode()).digest()[0] % 2 == 0
        steps = [{'tool': GATE_B_TOOL, 'args': {'kind': 'aim', 'request': {}},
                  'result': {'operation': GATE_B_TOOL, 'status': 'ok', 'summary': 'ok'}}] if call else []
        scenario[case['prompt']] = {'steps': steps, 'text': 'done', 'init': listing}
    return scenario


def _v2(check, *args):
    try:
        return check(*args)
    except v2_mod.FreezeError as exc:
        raise RunnerError(str(exc), exc.code) from exc


def v2_test_runs(home, candidate_sha: str, marker: str = '.V2T-') -> list[str]:
    """Runs of this store that already put ``candidate_sha`` on a test split (SPEC-078 P3: once per arm); ``marker``
    names the split's rollout ids."""
    root = store_mod.runs_root(home)
    found = []
    for path in sorted(root.glob('*/rollouts.jsonl')) if root.is_dir() else []:
        for line in path.read_text().splitlines():
            record = json.loads(line)
            if record.get('candidateSha256') == candidate_sha and marker in record.get('rolloutId', ''):
                found.append(path.parent.name)
                break
    return found


# SPEC-078 REQ-006: one redacted transcript record per scored attempt (joined to results.jsonl by attemptId), stored only under SPEC-074 consent `redacted` for the
# `rollout` source, so a prompt that scores 0/3 can be reviewed. The store redacts on ingest (C2) and leaves a
# content-free stub when a record is not clean; nothing here feeds an optimizer or the export path.
TRACE_SCHEMA = 'braid-lightning-rollout-trace/v0.1'
TRACE_LIMITS = ((12000, 8, 2000), (2000, 2, 500))  # (response chars, tool calls, chars per field); retried smaller


def _clip(text: str, limit: int) -> tuple[str, bool]:
    """Cut at ``limit`` and drop the word the cut split, so no partial token survives a later pattern scan."""
    return (text, False) if len(text) <= limit else (re.sub(r'\S+$', '', text[:limit]), True)


def trace_record(rollout_id: str, attempt_id: str, prompt_set: str, prompt: str, transcript, transcript_sha: str,
                 limits: tuple[int, int, int] = TRACE_LIMITS[0], redact=lambda text: text) -> dict:
    """The review record of one attempt: the prompt, the final text and the tool calls, each redacted by ``redact``
    before it is bounded (a cut never leaves part of a credential the patterns would have matched)."""
    text_cap, calls_cap, field_cap = limits
    response, cut = _clip(redact(str(transcript.text or '')), text_cap)
    calls = []
    for call in transcript.tool_calls[:calls_cap]:
        args, cut_args = _clip(redact(json.dumps(call.args, sort_keys=True, default=str, ensure_ascii=False)),
                               field_cap)
        output, cut_output = _clip(redact(str(call.output or '')), field_cap)
        cut = cut or cut_args or cut_output
        calls.append({'tool': str(call.tool or '')[:128], 'args': args, 'output': output,
                      'isError': bool(call.is_error)})
    return {'schema': TRACE_SCHEMA, 'rolloutId': rollout_id, 'attemptId': attempt_id, 'promptSet': prompt_set,
            'prompt': prompt, 'response': response, 'toolCalls': calls,
            'truncated': cut or len(transcript.tool_calls) > calls_cap, 'transcriptSha256': transcript_sha}


def store_trace(store, secrets, build) -> str:
    """Append ``build(limits)``; ``stored``, ``too-large``, the store's refusal code (a stub was left) or
    ``trace-error``. It never raises: a review record can not change a rollout's outcome or stop a run."""
    try:
        for limits in TRACE_LIMITS:
            try:
                store.append('trace', secrets.redact_json(build(limits)), secrets=tuple(secrets.values))
                return 'stored'
            except store_mod.StoreError as exc:
                if exc.code != 'store-shape':
                    return exc.code
        return 'too-large'
    except Exception:  # noqa: BLE001 - a corrupt content file, a full disk, an unsafe path: report, never crash
        return 'trace-error'


PROTOCOL = 'specs/072-lightning-prompt-optimization/evaluation-protocol.md'
PROTOCOL_FREEZE = 'specs/072-lightning-prompt-optimization/evidence/protocol-freeze.json'
FREEZE_SCHEMA = 'braid-lightning-protocol-freeze/v0.1'


def check_protocol_freeze(root: Path) -> str:
    """SPEC-072 REQ-001: held-out rollouts start only after the protocol hash is frozen and only while it holds."""
    path = root / PROTOCOL_FREEZE
    if not path.is_file():
        raise RunnerError('The evaluation protocol is not frozen; held-out runs are refused', 'protocol-not-frozen')
    freeze = json.loads(path.read_text())
    if freeze.get('schema') != FREEZE_SCHEMA or freeze.get('protocolPath') != PROTOCOL:
        raise RunnerError('Unknown protocol freeze record', 'protocol-not-frozen')
    actual = hashlib.sha256((root / PROTOCOL).read_bytes()).hexdigest()
    if actual != freeze.get('protocolSha256'):
        raise RunnerError('The evaluation protocol differs from its frozen hash', 'protocol-hash-mismatch')
    return actual


# SPEC-090 REQ-017 and REQ-045, SPEC-091 REQ-045: a run that spends quota under a gated specification starts only
# from a frozen protocol that carries the hash of its simulation records and only with the owner's dated yes line
# naming that protocol's hash. Minimal freeze contract (until T016 and the pilot freezes complete it): a JSON record
#   {"schema": GATE_FREEZE_SCHEMA, "specification": "SPEC-090", "protocolPath": "<file>", "protocolSha256": "<hex>",
#    "simulationRecords": [{"task": "T004", "path": "<file>", "sha256": "<hex>"}, ...]}
# under the specification's directory; every record's hash also appears in the protocol text, so the owner's yes,
# which names the protocol hash, covers the simulation evidence too. Owner yes line, in the specification's
# ``evidence/owner-yes.md``:  ``- YYYY-MM-DD SPEC-090 T020 run=<run-id> protocol=<sha256>`` (trailing text allowed).
GATE_FREEZE_SCHEMA = 'braid-lightning-gate-freeze/v0.1'


@dataclass(frozen=True)
class GatedSpec:
    directory: str
    simulation: tuple[str, ...]  # simulation tasks every run needs
    pilot_sized: tuple[str, ...] = ()  # extra tasks for runs sized from the pilot ...
    pilots: tuple[str, ...] = ()  # ... which every task except these pilots is


GATED = {
    'SPEC-090': GatedSpec('specs/090-lightning-evaluation-v2', ('T004', 'T005', 'T006', 'T007'), ('T019',),
                          ('T020', 'T024')),
    'SPEC-091': GatedSpec('specs/091-invocation-gate', ('T007',)),
}
# Prompt sets whose real runs need a gate: prompt set -> specification. Each gated split adds itself when it lands
# (SPEC-090 T020 onwards, SPEC-091 T008 onwards); a fake-host run spends no quota and needs none. The SPEC-090 gate A
# twin and split landed with the T016 freeze.
GOVERNED: dict[str, str] = {name: 'SPEC-090' for name in GATE_A_SETS}
_TASK = re.compile(r'T\d{3}')
_OWNER_YES = re.compile(r'- (\d{4}-\d{2}-\d{2}) (SPEC-\d{3}) (T\d{3}) run=(\S+) protocol=([0-9a-f]{64})(?:\s.*)?')
_SHA256 = re.compile(r'[0-9a-f]{64}')


@dataclass(frozen=True)
class RunGate:
    """The specification, task and frozen protocol record a quota-spending run is authorized under."""
    spec: str
    task: str
    freeze: str  # checkout-relative path of the freeze record


def _gated_file(root: Path, relative, directory: str | None = None) -> Path:
    """A checkout-relative path that stays inside the checkout (or ``directory``) and names a regular file."""
    base = root.resolve() / (directory or '')
    if not isinstance(relative, str) or not relative or Path(relative).is_absolute():
        raise RunnerError('A frozen path is checkout-relative', 'protocol-not-frozen')
    path = (root / relative).resolve()
    if not path.is_relative_to(base):
        raise RunnerError(f'{relative} is outside {directory or "the checkout"}', 'protocol-not-frozen')
    return path


def check_run_gate(root: Path, gate: RunGate, run_id: str | None) -> dict:
    """Refuse a gated run unless its frozen protocol holds, carries every required simulation record and an owner
    yes line names this specification, task, run and protocol hash. Returns the record a run report carries.

    Pure over the checkout: the SPEC-091 gate B laboratory calls it with ``RunGate('SPEC-091', ...)`` unchanged."""
    spec = GATED.get(gate.spec)
    if spec is None or not isinstance(gate.task, str) or not _TASK.fullmatch(gate.task):
        raise RunnerError('Unknown gated specification or task', 'config-enum')
    if gate.spec == 'SPEC-091':  # SC-057: a recorded REQ-046 stop refuses the tasks it skips, before any other check
        from . import lightning_gate_b as gate_b  # imports this module; resolved at call time
        try:
            gate_b.check_not_stopped(root, gate.task)
        except gate_b.GateBError as exc:
            raise RunnerError(str(exc).removeprefix(f'{exc.code}: '), exc.code) from exc
    path = _gated_file(root, gate.freeze, spec.directory)
    if not path.is_file():
        raise RunnerError(f'{gate.spec} runs need a frozen protocol record at {gate.freeze}', 'protocol-not-frozen')
    try:
        freeze = json.loads(path.read_text())
    except (ValueError, UnicodeDecodeError) as exc:
        raise RunnerError('The protocol freeze record is not JSON', 'protocol-not-frozen') from exc
    if not isinstance(freeze, dict) or freeze.get('schema') != GATE_FREEZE_SCHEMA \
            or freeze.get('specification') != gate.spec or not isinstance(freeze.get('simulationRecords'), list) \
            or not isinstance(freeze.get('protocolSha256'), str) or not _SHA256.fullmatch(freeze['protocolSha256']):
        raise RunnerError('Unknown protocol freeze record', 'protocol-not-frozen')
    protocol = _gated_file(root, freeze.get('protocolPath'))
    if not protocol.is_file():
        raise RunnerError('The frozen protocol is missing', 'protocol-not-frozen')
    raw = protocol.read_bytes()
    protocol_sha = hashlib.sha256(raw).hexdigest()
    if protocol_sha != freeze['protocolSha256']:
        raise RunnerError('The evaluation protocol differs from its frozen hash', 'protocol-hash-mismatch')
    carried = set(re.findall(r'(?<![0-9a-f])[0-9a-f]{64}(?![0-9a-f])', raw.decode('utf-8', errors='replace')))
    needed = spec.simulation + (() if gate.task in spec.pilots else spec.pilot_sized)
    records = {}
    for entry in freeze['simulationRecords']:
        if not isinstance(entry, dict) or set(entry) != {'task', 'path', 'sha256'} or entry['task'] in records:
            raise RunnerError('A simulation record entry is malformed or repeated', 'protocol-not-frozen')
        records[entry['task']] = entry
    checked = []
    for task in needed:
        entry = records.get(task)
        if entry is None or not isinstance(entry['sha256'], str) or not _SHA256.fullmatch(entry['sha256']) \
                or entry['sha256'] not in carried:
            raise RunnerError(f'The frozen protocol does not carry the {gate.spec} {task} simulation record hash',
                              'simulation-record-missing')
        source = _gated_file(root, entry['path'])
        if not source.is_file():
            raise RunnerError(f'The {gate.spec} {task} simulation record is missing', 'simulation-record-missing')
        if hashlib.sha256(source.read_bytes()).hexdigest() != entry['sha256']:
            raise RunnerError(f'The {gate.spec} {task} simulation record differs from its frozen hash',
                              'simulation-hash-mismatch')
        checked.append({'task': task, 'path': entry['path'], 'sha256': entry['sha256']})
    yes_path = f'{spec.directory}/evidence/owner-yes.md'
    wanted = f'{gate.spec} {gate.task} run={run_id} protocol={protocol_sha}'
    if not run_id:
        raise RunnerError(f'A gated run needs the run id its owner yes line in {yes_path} names', 'owner-yes-missing')
    yes_file = _gated_file(root, yes_path, spec.directory)
    lines = yes_file.read_text(errors='replace').splitlines() if yes_file.is_file() else []
    other_hash = False
    for line in lines:
        found = _OWNER_YES.fullmatch(line.strip())
        if not found:
            continue
        day, line_spec, task, line_run, sha = found.groups()
        try:
            dated = date.fromisoformat(day)
        except ValueError:
            continue
        if dated > date.today() or (line_spec, task, line_run) != (gate.spec, gate.task, run_id):
            continue
        if sha == protocol_sha:
            return {'specification': gate.spec, 'task': gate.task, 'runId': run_id, 'protocolSha256': protocol_sha,
                    'simulationRecords': checked, 'ownerYes': {'path': yes_path, 'date': day}}
        other_hash = True
    if other_hash:
        raise RunnerError(f'The owner yes line in {yes_path} for {gate.spec} {gate.task} run={run_id} names another '
                          f'protocol hash than {protocol_sha}', 'owner-yes-hash-mismatch')
    raise RunnerError(f'No dated owner yes line "- YYYY-MM-DD {wanted}" in {yes_path}', 'owner-yes-missing')


# SPEC-090 REQ-014: the run metadata a report needs per scored rollout, besides its ids (a None fails the report).
META_FIELDS = ('configDigest', 'hostCliVersion', 'model', 'pluginVersion', 'serverModel', 'toolCallCount',
               'skillInvoked', 'protocolSha256')


def skill_invoked(transcript, plugin: str = 'agent-braid') -> bool:
    """Whether a rollout invoked a skill of this plugin through the host's skill tool: Claude ``Skill`` names it
    ``<plugin>:<skill>``, OpenCode ``skill`` by its bare id, which this plugin's skills prefix with
    ``<plugin>-`` (``agent-braid-analyze``). A co-installed skill of another plugin does not count."""
    for call in transcript.tool_calls:
        if call.tool not in ('Skill', 'skill') or not isinstance(call.args, dict):
            continue
        name = call.args.get('skill', call.args.get('name'))
        if isinstance(name, str) and (name == plugin or name.startswith(f'{plugin}:')
                                 or (':' not in name and name.startswith(f'{plugin}-'))):
            return True
    return False


def plugin_version(plugin_dir: Path) -> str | None:
    """The version the measured plugin declares (Claude manifest first, then the portable one)."""
    for manifest in (plugin_dir / '.claude-plugin/plugin.json', plugin_dir / 'plugin.json'):
        try:
            version = json.loads(manifest.read_text()).get('version')
        except (OSError, ValueError, AttributeError):
            continue
        if isinstance(version, str) and version:
            return version[:128]
    return None


def metadata_report(home, run_id: str) -> dict:
    """Per-rollout run metadata of every scored rollout (SPEC-090 REQ-014, SC-019); a missing field fails it."""
    store = store_mod.RunStore(home, run_id)
    try:
        manifest = store.manifest()
        meta = {m['attemptId']: m for m in store.read_meta()}
        results = [r.value for r in store.read('result')]
    except store_mod.StoreError as exc:
        raise RunnerError(str(exc), exc.code) from exc
    rows, gates = [], set()
    for result in results:
        if result['refusal'] or result['stop']:
            continue
        entry = meta.get(result['attemptId'])
        if entry is not None and lab_hosts.SYNTHETIC_MODEL in (entry['serverModel'] or '').split(','):
            continue  # a host API error recorded before the synthetic model was recognised: never a scored rollout
        if entry is None or entry['rolloutId'] != result['rolloutId']:
            raise RunnerError(f'No run metadata for {result["rolloutId"]}', 'report-field-missing')
        missing = [k for k in META_FIELDS if entry[k] is None and k != 'protocolSha256']  # None: an ungated run
        if entry['configDigest'] != manifest['configDigest'] or entry['runId'] != run_id:
            missing.append('configDigest')
        if missing:
            raise RunnerError(f'{result["rolloutId"]} lacks {", ".join(missing)}', 'report-field-missing')
        gates.add(entry['protocolSha256'])
        rows.append({'rolloutId': result['rolloutId'], 'attemptId': result['attemptId'],
                     **{k: entry[k] for k in META_FIELDS}})
    if not rows:
        raise RunnerError(f'Run {run_id} has no scored rollout to report', 'report-field-missing')
    if len(gates) > 1:  # a run is gated on every rollout or on none (a resume re-checks the same gate)
        raise RunnerError(f'Run {run_id} mixes rollouts of different gates', 'report-field-missing')
    return {'runId': run_id, 'configDigest': manifest['configDigest'], 'rollouts': rows,
            'executionAuthorization': False}


# Run with the pinned worktree first on sys.path, so its own driver and build script are imported.
# --- SPEC-090 T012: drift controls (REQ-013, REQ-021, REQ-037, REQ-040) -----------------------------------------
# The OD values live in a `drift` block of the gate freeze record, bound to the owner-approved protocol bytes by its
# sha256 appearing in the protocol text (as the simulation records are). `run_session` executes one session of a
# gated run through an injected rollout executor and keeps a per-run ledger (`sessions.jsonl`).
DRIFT_SCHEMA = 'braid-lightning-drift/v0.1'
DRIFT_KINDS = ('development', 'held-out', 'audit')
FROZEN_KINDS = ('held-out', 'audit')  # split data: uniform allocation only, quota precheck, scored once
DRIFT_VERDICTS = {'hold': 'held', 'invalidate': 'invalidated'}  # OD-19 action -> verdict (REQ-038, REQ-040)
CHANGE_STOPS = ('host-changed', 'model-changed')  # session stops that block a frozen resume (REQ-037 c, g)
# A rollout whose Claude Code transcript holds a synthetic assistant message (`lab_hosts.SYNTHETIC_MODEL`: the host's
# own placeholder for an API error it gave up on, or an interruption). It is refused, never scored; in a session it
# stops the session with its slot unfilled, like a quota stop, so a later session re-runs it. No model changed.
HOST_API_ERROR = 'host-api-error'


@dataclass(frozen=True)
class DriftProtocol:
    """The frozen drift parameters of one gated run: pins (REQ-013 a, REQ-037), OD-20 anchors, OD-19 alpha and action,
    the block seed and the allocation. Unpinned values parse; `check_pins` refuses them before any rollout."""
    kind: str
    host: str
    hostCliVersion: str | None
    autoUpdate: bool
    model: str | None
    anchorPrompts: int
    anchorRepetitions: int
    anchorRuns: int
    alpha: float
    action: str
    seed: int
    allocation: str

    @classmethod
    def parse(cls, value) -> 'DriftProtocol':
        names = set(cls.__dataclass_fields__)
        def bad(why: str):
            return RunnerError(f'Invalid drift protocol: {why}', 'drift-protocol-invalid')
        if not isinstance(value, dict) or set(value) != names | {'schema'} or value['schema'] != DRIFT_SCHEMA:
            raise bad('keys or schema')
        if value['kind'] not in DRIFT_KINDS or value['host'] not in CREDENTIALS \
                or value['action'] not in DRIFT_VERDICTS:
            raise bad('kind, host or action')
        for key in ('hostCliVersion', 'model'):
            if value[key] is not None and not (isinstance(value[key], str) and 0 < len(value[key]) <= 128):
                raise bad(key)
        if type(value['autoUpdate']) is not bool or type(value['seed']) is not int \
                or not (isinstance(value['allocation'], str) and value['allocation']):
            raise bad('autoUpdate, seed or allocation')
        if type(value['anchorPrompts']) is not int or value['anchorPrompts'] < 1 \
                or value['anchorRepetitions'] != 1 or type(value['anchorRepetitions']) is not int \
                or value['anchorRuns'] != 2 or type(value['anchorRuns']) is not int:
            raise bad('anchor size (OD-20: prompts x 1 repetition x 2 runs)')
        if type(value['alpha']) not in (int, float) or not 0 < value['alpha'] < 0.5:
            raise bad('alpha')
        return cls(**{name: value[name] for name in names})

    @property
    def sha256(self) -> str:
        value = {'schema': DRIFT_SCHEMA, **{name: getattr(self, name) for name in self.__dataclass_fields__}}
        return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def load_drift(root: Path, gate: RunGate) -> DriftProtocol:
    """The drift block of a gate freeze record, after `check_run_gate` has verified the protocol bytes."""
    spec = GATED.get(gate.spec)
    if spec is None:
        raise RunnerError('Unknown gated specification or task', 'config-enum')
    freeze = json.loads(_gated_file(root, gate.freeze, spec.directory).read_text())
    if 'drift' not in freeze:
        raise RunnerError('The protocol freeze record has no drift block', 'protocol-not-frozen')
    drift = DriftProtocol.parse(freeze['drift'])
    text = _gated_file(root, freeze.get('protocolPath')).read_text(errors='replace')
    if drift.sha256 not in set(re.findall(r'(?<![0-9a-f])[0-9a-f]{64}(?![0-9a-f])', text)):
        raise RunnerError(f'The frozen protocol does not carry the drift block hash {drift.sha256}',
                          'protocol-not-frozen')
    return drift


def auto_update_off(host: str, env: dict[str, str]) -> bool:
    """Claude Code reads DISABLE_AUTOUPDATER; OpenCode reads `autoupdate` in its private opencode.json."""
    if host == 'claude-code':
        return env.get('DISABLE_AUTOUPDATER') == '1'
    try:
        config = json.loads((Path(env['XDG_CONFIG_HOME']) / 'opencode' / 'opencode.json').read_text())
    except (KeyError, OSError, ValueError):
        return False
    return isinstance(config, dict) and config.get('autoupdate') is False


def model_matches(pin: str, reported) -> bool:
    """The server-reported model is the pinned id or a dated snapshot of it (`<pin>-YYYYMMDD`)."""
    return isinstance(reported, str) and re.fullmatch(re.escape(pin) + r'(?:-\d{8})?', reported) is not None


def check_pinned(drift: DriftProtocol, version: str | None, model: str | None) -> None:
    """SC-057: the frozen protocol pins a host CLI version and a model, and the run reports both."""
    if drift.hostCliVersion is None or version is None:
        raise RunnerError('A real run needs a pinned host CLI version', 'host-unpinned')
    if drift.model is None or model is None:
        raise RunnerError('A real run needs a pinned model', 'model-unpinned')


def check_pins(drift: DriftProtocol, host: str, version: str | None, env: dict[str, str], model: str | None,
               pin: tuple[str | None, str | None] | None = None) -> None:
    """SC-057 and SC-042: refuse before any rollout an unpinned or auto-updating host, or a host or model other than
    the pinned one. ``pin`` is the effective (version, model) after a development re-baseline."""
    check_pinned(drift, version, model)
    version_pin, model_pin = pin or (drift.hostCliVersion, drift.model)
    if host != drift.host:
        raise RunnerError(f'The frozen protocol pins {drift.host}, not {host}', 'host-pin-mismatch')
    if drift.autoUpdate is not False or not auto_update_off(host, env):
        raise RunnerError('A real run needs host auto-update off', 'host-auto-update-on')
    if version != version_pin:
        raise RunnerError(f'The installed host is {version!r}, the pinned one {version_pin!r}', 'host-pin-mismatch')
    if model != model_pin:
        raise RunnerError(f'The configured model is {model!r}, the pinned one {model_pin!r}', 'model-pin-mismatch')


def check_allocation(drift: DriftProtocol, allocation: str) -> None:
    """SC-026: held-out and audit data are collected on the fixed uniform schedule only (REQ-021)."""
    if drift.kind in FROZEN_KINDS and (allocation != 'uniform' or drift.allocation != 'uniform'):
        raise RunnerError(f'A {drift.kind} run takes the fixed uniform schedule, not {allocation!r}',
                          'adaptive-allocation-refused')


def quota_precheck(drift: DriftProtocol, slots: int, remaining: int | None) -> None:
    """SC-059: a held-out (or audit) session starts only when the remaining quota estimate covers all its rollouts."""
    if drift.kind in FROZEN_KINDS and (type(remaining) is not int or remaining < slots):
        raise RunnerError(f'The remaining quota estimate {remaining!r} does not cover the {slots} rollouts of this '
                          f'{drift.kind} session', 'quota-insufficient')


@dataclass(frozen=True)
class Slot:
    """One scheduled rollout: an arm on a (prompt, repetition) slot, or an A/A anchor run (anchor 1 or 2)."""
    arm: str
    prompt: str
    repetition: int
    anchor: int = 0

    @property
    def key(self) -> str:
        return f'{self.arm}|{self.prompt}|{self.repetition}|{self.anchor}'


def schedule(drift: DriftProtocol, arms: list[str], slots: list[tuple[str, int]], pool: list[str],
             pool_set: str) -> list[Slot]:
    """SC-018: the session order, reproducible from the frozen seed. The first arm runs the OD-20 anchor prompts at
    the start (run 1) and at the end (run 2); between them each (prompt, repetition) is a block running every arm
    once, blocks and arms within a block in seeded random order. During held-out runs anchors are development
    prompts only (REQ-013 c). The order is the frozen order a resume fills (REQ-037 e)."""
    if drift.kind in FROZEN_KINDS and pool_set != 'development':
        raise RunnerError('A/A anchors of a frozen-split run are development prompts only', 'anchor-not-development')
    if not arms or len(set(arms)) != len(arms) or len(set(slots)) != len(slots) or len(set(pool)) != len(pool):
        raise RunnerError('Arms, slots and anchor prompts must be unique', 'config-enum')
    if any('|' in str(name) for name in [*arms, *pool, *(prompt for prompt, _ in slots)]) \
            or any(type(rep) is not int or rep < 1 for _, rep in slots):
        raise RunnerError('Arm and prompt ids carry no "|"; repetitions are positive integers', 'config-enum')
    if len(pool) < drift.anchorPrompts:
        raise RunnerError(f'{drift.anchorPrompts} anchor prompts need a pool of at least that size', 'config-range')
    rng = random.Random(drift.seed)
    anchors = rng.sample(sorted(pool), drift.anchorPrompts)
    first = [Slot(arms[0], prompt, 1, 1) for prompt in anchors]
    blocks = sorted(slots)  # the order depends on the seed only, not on the caller's order
    rng.shuffle(blocks)
    order = []
    for prompt, repetition in blocks:
        block = list(arms)
        rng.shuffle(block)
        order += [Slot(arm, prompt, repetition) for arm in block]
    last = [Slot(arms[0], prompt, 1, 2) for prompt in rng.sample(anchors, len(anchors))]
    return first + order + last


def aa_drift(first: dict[str, bool], second: dict[str, bool], alpha: float) -> dict:
    """OD-19: the two-sided exact paired bound on the A/A difference in per-rollout valid rate, at the OD-1 alpha.
    Conditional on the d discordant pairs, b ~ Binomial(d, p) and the difference is d/n (2p - 1); the Clopper-Pearson
    bounds on p at alpha/2 each map to it, and the bound excludes zero exactly when the exact McNemar test rejects."""
    if not first or set(first) != set(second):
        raise RunnerError('A/A anchors must pair the same prompts', 'anchor-mismatch')
    b = sum(1 for k in first if first[k] and not second[k])
    c = sum(1 for k in first if second[k] and not first[k])
    n, d = len(first), b + c
    if d == 0:
        return {'b': 0, 'c': 0, 'pairs': n, 'lower': 0.0, 'upper': 0.0, 'excludesZero': False}
    low = stats_mod.clopper_pearson_lower(b, d, alpha / 2)
    high = stats_mod.clopper_pearson_upper(b, d, alpha / 2)
    return {'b': b, 'c': c, 'pairs': n, 'lower': d / n * (2 * low - 1), 'upper': d / n * (2 * high - 1),
            'excludesZero': low > 0.5 or high < 0.5}


def check_sizing_current(estimates: dict[str, float], intervals: dict[str, list[float]]) -> None:
    """SC-058: after a re-baseline every pilot estimate must lie in its recorded interval; otherwise sizing reruns
    before the next freeze."""
    for name, value in estimates.items():
        interval = intervals.get(name)
        if not (isinstance(interval, (list, tuple)) and len(interval) == 2 and interval[0] <= value <= interval[1]):
            raise RunnerError(f'The pilot estimate {name}={value!r} lies outside its recorded interval {interval!r}; '
                              'sizing must rerun before the next freeze', 'sizing-rerun-required')


class SessionStop(Exception):
    """Raised by a rollout executor for a quota stop, a host API error or a host change; the slot is not completed
    (REQ-037 c)."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def schedule_sha256(slots: list[Slot]) -> str:
    """The hash of a session order; every session of a run and its verdict use the first session's schedule."""
    return hashlib.sha256('\n'.join(slot.key for slot in slots).encode()).hexdigest()


def _check_schedule(entries: list[dict], slots: list[Slot]) -> None:
    recorded = next((e['scheduleSha256'] for e in entries if e['event'] == 'open'), None)
    if recorded is not None and recorded != schedule_sha256(slots):
        raise RunnerError('The schedule differs from the one this run started with (REQ-037 e, f)', 'schedule-mismatch')


def _ledger(store, event: str, **fields) -> dict:
    entry = {'schema': store_mod.SESSION_SCHEMA, 'runId': store.run_id, 'event': event, **fields}
    store.append_session(entry)
    return entry


def _anchor_run(entries: list[dict], session: int, run: int) -> dict[str, bool]:
    found = {}
    voided = {e['key'] for e in entries if e['event'] == 'void' and e['session'] == session}
    for entry in entries:
        if entry['event'] == 'slot' and entry['session'] == session and entry['key'] not in voided:
            arm, prompt, _, anchor = entry['key'].rsplit('|', 3)
            if anchor == str(run):
                found[prompt] = entry['valid']
    return found


def filled_slots(entries: list[dict]) -> dict[str, dict]:
    """The scored slots (anchors excluded) a session ledger fills, by key: the latest `slot` event of each key that no
    later `void` event of the same session takes back. Every reader of filled slots goes through this."""
    filled: dict[str, dict] = {}
    for entry in entries:
        if entry['event'] == 'slot' and entry['key'].endswith('|0'):
            filled[entry['key']] = entry
        elif entry['event'] == 'void' and entry['key'] in filled \
                and filled[entry['key']]['session'] == entry['session']:
            del filled[entry['key']]
    return filled


def _synthetic_slot(entry: dict, pin: str | None) -> bool:
    """A slot recorded before Claude Code's synthetic model was recognised: its server models name
    `lab_hosts.SYNTHETIC_MODEL` and every other one is the session's pinned model (or there is none)."""
    models = (entry.get('serverModel') or '').split(',')
    return pin is not None and lab_hosts.SYNTHETIC_MODEL in models \
        and all(model_matches(pin, m) for m in models if m != lab_hosts.SYNTHETIC_MODEL)


def void_host_api_errors(store, entries: list[dict], drift: DriftProtocol) -> list[dict]:
    """Append a `void` event (reason `host-api-error`) for every recorded slot of a development run whose only model
    mismatch is a synthetic entry (`_synthetic_slot`, against the model its session opened with), and return the
    ledger read again. Such a slot was a host API error, not a scored rollout and not a model change: once voided, it
    is unfilled and the `model-changed` stop it caused is cleared, so the next session re-runs it with no re-baseline.
    Deterministic, append-only and idempotent; a held-out or audit split is never touched (REQ-037 g stands)."""
    if drift.kind in FROZEN_KINDS:
        return entries
    opened = {e['session']: e['model'] for e in entries if e['event'] == 'open'}
    voided = {(e['session'], e['key']) for e in entries if e['event'] == 'void'}
    due = [e for e in entries if e['event'] == 'slot' and (e['session'], e['key']) not in voided
           and _synthetic_slot(e, opened.get(e['session']))]
    for entry in due:
        _ledger(store, 'void', session=entry['session'], key=entry['key'], reason=HOST_API_ERROR)
    return store.read_sessions() if due else entries


def _history(entries: list[dict], drift: DriftProtocol) -> dict:
    """What earlier sessions and re-baselines left: pin, hold, change stop, filled slots and the anchor baseline.
    A `void` event unfills its slot and, when that slot is the one whose model stopped its session, clears the stop."""
    state = {'pin': (drift.hostCliVersion, drift.model), 'hold': False, 'changed': False, 'filled': set(),
             'baseline': None, 'sessions': 0, 'invalidated': False, 'scored': False}
    last_slot: dict[int, str] = {}
    change_slot = None
    for entry in entries:
        event = entry['event']
        if event == 'open':
            state['sessions'] = entry['session']
        elif event == 'slot':
            last_slot[entry['session']] = entry['key']
        elif event == 'void' and (entry['session'], entry['key']) == change_slot:
            state['changed'] = False
        elif event == 'close':
            state['hold'] |= entry['action'] == 'hold'
            state['invalidated'] |= entry['action'] == 'invalidate'
            state['changed'] = entry['stop'] in CHANGE_STOPS
            change_slot = (entry['session'], last_slot.get(entry['session'])) if entry['stop'] == 'model-changed' \
                else None
            run1 = _anchor_run(entries, entry['session'], 1)
            if len(run1) == drift.anchorPrompts:
                state['baseline'] = run1
        elif event == 'spent':
            state['invalidated'] |= entry['reason'] == 'invalidated'
            state['scored'] |= entry['reason'] == 'scored'
        elif event == 'rebaseline':
            state['hold'] = state['changed'] = False
            state['baseline'] = {k.rsplit('|', 3)[1]: v for k, v in entry['anchors'] if k.endswith('|1')}
            state['pin'] = (entry['hostCliVersion'], entry['model'])  # a frozen re-baseline keeps its pins
    state['filled'] = set(filled_slots(entries))
    return state


def check_unspent(home, run_id: str, gate: dict) -> None:
    """SC-060: a frozen split another run has spent is not scored again (REQ-037 h)."""
    for manifest in store_mod.list_runs(home):
        if manifest['runId'] == run_id:
            continue
        for entry in store_mod.RunStore(home, manifest['runId']).read_sessions():
            if entry['event'] == 'spent' and (entry['protocolSha256'], entry['task']) == \
                    (gate['protocolSha256'], gate['task']):
                raise RunnerError(f"Run {manifest['runId']} already spent this {gate['task']} split",
                                  'split-spent')


def drift_verdict(entries: list[dict], slots: list[Slot]) -> str | None:
    """The drift part of a gate verdict (REQ-038 b-d): `invalidated` for an invalidating event, `held` for an OD-19
    hold not cleared by a re-baseline or an unfilled slot; None leaves the verdict to the gate statistics."""
    _check_schedule(entries, slots)
    invalid = any(e['event'] == 'spent' and e['reason'] == 'invalidated' or
                  e['event'] == 'close' and e['action'] == 'invalidate' for e in entries)
    if invalid:
        return 'invalidated'
    hold = False
    for entry in entries:
        if entry['event'] == 'close' and entry['action'] == 'hold':
            hold = True
        elif entry['event'] == 'rebaseline':
            hold = False
    filled = set(filled_slots(entries))
    return 'held' if hold or any(s.key not in filled for s in slots if not s.anchor) else None


def _perform(store, perform, slot: Slot, session: int | None, model_pin: str) -> tuple[bool | None, str | None]:
    """One rollout through the executor: (valid, stop). A model other than the pinned one stops after recording."""
    try:
        outcome = perform(slot)
    except SessionStop as exc:
        return None, exc.code
    if not isinstance(outcome, dict) or type(outcome.get('valid')) is not bool:
        raise RunnerError('A rollout executor returns {"valid": bool, "serverModel": str | None}', 'config-enum')
    server = outcome.get('serverModel')
    server = server[:128] if isinstance(server, str) and server else None
    if session is not None:
        _ledger(store, 'slot', session=session, key=slot.key, valid=outcome['valid'], serverModel=server)
    return outcome['valid'], None if model_matches(model_pin, server) else 'model-changed'


def run_session(home, store, drift: DriftProtocol, *, gate: dict, slots: list[Slot], perform, host: str,
                version: str | None, env: dict[str, str], model: str | None, quota_remaining: int | None,
                allocation: str = 'uniform') -> dict:
    """Run one session of a gated run (REQ-013, REQ-037, REQ-040). Every refusal comes before any rollout and leaves
    the split unspent, except a frozen-split resume blocked by a host or model change, which is invalidated and spends
    the split (REQ-037 g). A session runs the anchors' run 1, compares them with the latest baseline under OD-19, fills
    only the unfilled slots in frozen order, then runs the anchors' run 2; the OD-19 action applies at close."""
    entries = store.read_sessions()
    frozen = drift.kind in FROZEN_KINDS
    state = _history(entries, drift)
    if state['invalidated']:
        raise RunnerError('This run is invalidated; its split is spent and is not rescored', 'split-invalidated')
    check_allocation(drift, allocation)
    _check_schedule(entries, slots)
    entries = void_host_api_errors(store, entries, drift)
    state = _history(entries, drift)
    if frozen:
        check_unspent(home, store.run_id, gate)
    check_pinned(drift, version, model)  # a configuration mistake refuses; it never invalidates (SC-057)
    if state['sessions'] and (state['changed'] or (version, model) != state['pin']):
        if frozen:
            _ledger(store, 'spent', protocolSha256=gate['protocolSha256'], task=gate['task'], reason='invalidated')
            raise RunnerError(f'The host or model changed since the last session of this {drift.kind} run: the run '
                              'is invalidated and the split is spent', 'resume-host-changed')
        raise RunnerError('The host or model changed since the last session: re-baseline first', 'rebaseline-required')
    if state['hold']:
        raise RunnerError('An OD-19 hold is in force: re-baseline first', 'rebaseline-required')
    check_pins(drift, host, version, env, model, pin=state['pin'])
    todo = [s for s in slots if not s.anchor and s.key not in state['filled']]
    if state['sessions'] and not todo:
        raise RunnerError('Every slot of this run is filled; another session would only rescore its anchors',
                          'run-complete')
    runs = {run: [s for s in slots if s.anchor == run] for run in (1, 2)}
    quota_precheck(drift, len(todo) + len(runs[1]) + len(runs[2]), quota_remaining)
    if frozen and not state['scored']:
        _ledger(store, 'spent', protocolSha256=gate['protocolSha256'], task=gate['task'], reason='scored')
    session = state['sessions'] + 1
    _ledger(store, 'open', session=session, hostCliVersion=version, model=model, scheduleSha256=schedule_sha256(slots))
    stop = action = within = between = None
    anchors: dict[int, dict[str, bool]] = {1: {}, 2: {}}

    def go(slot: Slot) -> bool:
        nonlocal stop
        valid, stop = _perform(store, perform, slot, session, state['pin'][1])
        if valid is not None and slot.anchor:
            anchors[slot.anchor][slot.prompt] = valid
        if valid is not None and not slot.anchor:
            state['filled'].add(slot.key)
        return stop is None

    if all(go(slot) for slot in runs[1]) and state['baseline'] is not None:
        between = aa_drift(state['baseline'], anchors[1], drift.alpha)
        action = drift.action if between['excludesZero'] else None
    if stop is None and action is None and all(go(slot) for slot in todo) and all(go(slot) for slot in runs[2]):
        within = aa_drift(anchors[1], anchors[2], drift.alpha)
        action = drift.action if within['excludesZero'] else None
    _ledger(store, 'close', session=session, stop=stop, withinSession=within, betweenSessions=between, action=action)
    if action == 'invalidate' and frozen:
        _ledger(store, 'spent', protocolSha256=gate['protocolSha256'], task=gate['task'], reason='invalidated')
    unfilled = sum(1 for s in slots if not s.anchor and s.key not in state['filled'])
    verdict = DRIFT_VERDICTS[action] if action else ('held' if unfilled else None)
    return {'session': session, 'stop': stop, 'withinSession': within, 'betweenSessions': between, 'action': action,
            'verdict': verdict, 'unfilled': unfilled, 'executionAuthorization': False}


def rebaseline(store, drift: DriftProtocol, *, gate: dict, slots: list[Slot], perform, twin, host: str, version: str | None,
               env: dict[str, str], model: str | None) -> dict:
    """REQ-013 (e): rerun the A/A pair and the twin on the current host. A development re-baseline re-pins the run
    to this host and model; a frozen split re-baselines only on its frozen pins (a change invalidates it instead).
    A re-baseline whose own A/A pair drifts, or that stops, records nothing."""
    entries = store.read_sessions()
    state = _history(entries, drift)
    if state['invalidated']:
        raise RunnerError('This run is invalidated; its split is spent and is not rescored', 'split-invalidated')
    _check_schedule(entries, slots)
    entries = void_host_api_errors(store, entries, drift)
    state = _history(entries, drift)
    check_pinned(drift, version, model)
    if drift.kind in FROZEN_KINDS and state['changed']:
        _ledger(store, 'spent', protocolSha256=gate['protocolSha256'], task=gate['task'], reason='invalidated')
        raise RunnerError(f'The host or model changed during this {drift.kind} run: the run is invalidated and the '
                          'split is spent', 'resume-host-changed')
    if drift.kind in FROZEN_KINDS and (version, model) != (drift.hostCliVersion, drift.model):
        raise RunnerError(f'A {drift.kind} run re-baselines only on its frozen host and model', 'resume-host-changed')
    if not (state['hold'] or state['changed'] or (state['sessions'] and (version, model) != state['pin'])):
        raise RunnerError('No hold, host change or model change calls for a re-baseline', 'rebaseline-not-needed')
    check_pins(drift, host, version, env, model, pin=(version, model))
    results: dict[int, dict[str, bool]] = {1: {}, 2: {}}
    anchors = []
    for slot in [s for s in slots if s.anchor]:
        valid, stop = _perform(store, perform, slot, None, model)
        if stop:
            raise RunnerError(f'The re-baseline stopped: {stop}', stop)
        results[slot.anchor][slot.prompt] = valid
        anchors.append([slot.key, valid])
    aa = aa_drift(results[1], results[2], drift.alpha)
    if aa['excludesZero']:
        raise RunnerError('The re-baseline A/A pair drifts under OD-19', 'aa-drift')
    return _ledger(store, 'rebaseline', hostCliVersion=version, model=model, twinRunId=twin(), anchors=anchors, aa=aa)


SESSION_STOP_REFUSALS = ('credential-leak', 'route-unverified')  # rollout refusals that end the session unfilled


@dataclass(frozen=True)
class LabArm:
    """One arm a session laboratory measures: the plugin build it runs and the sha256 of that build's packaged analyze
    skill, which its rollouts record as the candidate digest."""
    plugin_dir: Path
    candidate_sha256: str
    # SPEC-090 OD-4 lever (2026-12-02): stop each rollout right after its first `analyze-work` result. Gate A scores
    # only `validFirstAttempt`, which that result fixes; nothing a rollout writes before it changes.
    stop_after_first_attempt: bool = False
    # SPEC-090 T024 v2 (owner decision 2026-12-02, option B): on an unstopped arm, also replay the stop on the finished
    # stdout (`lightning_hosts.first_attempt_cut`) and record whether the scored first attempt and its validity are
    # unchanged. Measurement only: what the rollout records and scores is never changed.
    audit_first_attempt_cut: bool = False


def lab_rollout_id(host: str, slot: Slot) -> str:
    """The rollout id of a slot; the attempts of one slot share it (a quota-stopped attempt is retried)."""
    return f'{host}.{slot.arm}.{slot.prompt}.r{slot.repetition}.a{slot.anchor}'


def _lab_cases(root: Path, relative: str) -> tuple[dict[str, dict], str]:
    try:
        path = _gated_file(root, relative)
        raw = path.read_bytes()
        value = json.loads(raw)
        # SPEC-069 prompt files list `cases`; a SPEC-091 gate B item file lists `items` (id, class, prompt).
        cases = {case['id']: case for case in value['cases' if 'cases' in value else 'items']}
    except (RunnerError, OSError, ValueError, KeyError, TypeError) as exc:
        raise RunnerError(f'{relative} is not a prompt file of this checkout', 'config-enum') from exc
    return cases, hashlib.sha256(raw).hexdigest()


def check_governed_session(root: Path, gate: RunGate | None, prompt_set: str, prompt_file: str, *,
                           fake_hosts: bool) -> None:
    """A governed prompt set runs from its own prompt file, under its specification's gate and one of its tasks; a
    governed prompt file never runs under another prompt-set name (which would drop its held-out canary)."""
    try:
        path = _gated_file(root, prompt_file)
    except RunnerError as exc:
        raise RunnerError(f'{prompt_file} is not a prompt file of this checkout', 'config-enum') from exc
    owner = next((name for name, (relative, _) in GATE_A_SETS.items() if (root / relative).resolve() == path), None)
    if path.is_relative_to((root / GATE_A_DIR).resolve()) and owner != prompt_set:
        # the reserve and pool never run in a laboratory; the twin and split only under their own names
        raise RunnerError(f'{prompt_file} is a gate A file that runs as {owner or "no prompt set"}, not {prompt_set}',
                          'config-enum')
    if prompt_set not in GOVERNED:
        return
    if prompt_set in GATE_A_SETS and owner != prompt_set:
        raise RunnerError(f'A {prompt_set} session runs from {GATE_A_SETS[prompt_set][0]}', 'config-enum')
    if gate is None:
        if not fake_hosts:
            raise RunnerError(f'A real {prompt_set} run needs its {GOVERNED[prompt_set]} frozen protocol and owner yes '
                              'record', 'owner-yes-missing')
        return
    if gate.spec != GOVERNED[prompt_set]:
        raise RunnerError(f'A {prompt_set} run is authorized under {GOVERNED[prompt_set]}, not {gate.spec}',
                          'owner-yes-missing')
    if prompt_set in GATE_A_SETS and gate.task not in GATE_A_SETS[prompt_set][1]:
        raise RunnerError(f'A {prompt_set} run is authorized under task {"/".join(GATE_A_SETS[prompt_set][1])}, '
                          f'not {gate.task}', 'owner-yes-missing')


def run_lab_session(home, run_id: str, gate: RunGate | None, *, arms: dict[str, LabArm], prompt_file: str,
                    blocks: list[tuple[str, int]], prompt_set: str, config: dict, model: str | None,
                    drift: DriftProtocol | None = None,
                    fake_hosts: bool = False, fake_variant: str = 'default', environ: dict[str, str] | None = None,
                    laboratory: str | None = None, co_skills_dir: Path | None = None,
                    quota_remaining: int | None = None) -> dict:
    """Drive one `run_session` session in the laboratory: the rollout executor of a gated run (SPEC-090 T020; the
    SPEC-091 gate B laboratory passes its ``laboratory`` profile name).

    A real session needs a gate: `check_run_gate` runs before anything else, and the drift block of that gate's freeze
    record is the only drift protocol it accepts; a pilot task (T020) takes a development block only. The session order
    is `schedule` over ``blocks`` ((prompt, repetition) of ``prompt_file``) with the first arm's A/A anchors drawn from
    the SPEC-069 development prompts (REQ-013 c); every result records the sha256 of the file its prompt came from. A
    real arm's build must carry the packaged analyze skill its candidate digest names. Each arm runs in its own private
    profile on the same host binary and model, sequentially (``parallel`` 1), through the SPEC-071 pipeline. A quota
    stop (also one behind a timeout), a credential leak, an unverified route, an isolation failure, a host API error
    (`HOST_API_ERROR`) or a rollout with no server-reported model stops the session with the slot unfilled, so a later
    session fills it (REQ-037).

    ``laboratory`` names the `lightning_hosts` profile the configuration's `target.lab` names (None: SPEC-069). The
    SPEC-091 gate B profile (T003) runs real sessions under a SPEC-091 gate only, after the owner's approval of its
    pinned skill list (OD-5); its record enters the configuration digest (REQ-004); each arm installs the pinned
    co-installed skills from ``co_skills_dir``, only where the local copy matches its pin; its sandbox also denies
    every checkout's `specs/` and the home stores of `LAB_HOME_DENIED` (REQ-022)."""
    check_parallel(config)  # SPEC-090 REQ-018: before anything else, as in run()
    os.environ['PATH'] = _search_path()  # `lightning_hosts` starts `ps` and `sandbox-exec` by name, from this process
    environ = dict(os.environ if environ is None else environ)
    root = checkout_root()
    if gate is None:
        if not fake_hosts:
            raise RunnerError('A real laboratory session runs under a gated specification with its frozen protocol and '
                              'owner yes record', 'owner-yes-missing')
        if drift is None or drift.kind in FROZEN_KINDS:
            raise RunnerError('A fake session without a gate takes a development drift protocol', 'config-enum')
        gate_record = None
    else:
        gate_record = check_run_gate(root, gate, run_id)
        frozen = load_drift(root, gate)
        if drift is not None and drift != frozen:
            raise RunnerError('A gated session runs on the drift block of its freeze record', 'drift-protocol-invalid')
        drift = frozen
        if gate.task in GATED[gate.spec].pilots and drift.kind != 'development':
            raise RunnerError(f'The {gate.spec} {gate.task} pilot is a development run', 'drift-protocol-invalid')
    if drift.host != 'claude-code':  # OpenCode reports no server model, which REQ-013 records per rollout
        raise RunnerError('A laboratory session runs on claude-code', 'config-enum')
    try:
        lab_profile = lab_hosts.lab_profile(laboratory) if laboratory is not None else None
    except lab_hosts.LabError as exc:
        raise RunnerError(str(exc), exc.code) from exc
    lab_name = lab_profile.name if lab_profile is not None else lab_hosts.SPEC069_LAB
    if config['target']['lab'] != lab_name:
        raise RunnerError(f"The configuration names the {config['target']['lab']} laboratory and the session the "
                          f'{lab_name} one', 'lab-record-mismatch')
    lab_record = None
    if lab_name != lab_hosts.SPEC069_LAB:
        if gate is not None and gate.spec != 'SPEC-091':
            raise RunnerError(f'The {lab_name} laboratory runs under a SPEC-091 gate', 'lab-gate-mismatch')
        if gate is not None and lab_profile.approval is None:
            raise RunnerError(f"The {lab_name} co-installed skill list awaits the owner's approval (OD-5)",
                              'lab-unapproved')
        if lab_profile.skills and co_skills_dir is None:
            raise RunnerError(f'The {lab_name} laboratory installs its pinned co-installed skills from a local copy',
                              'skill-pin-mismatch')
        try:  # before any store or host: a copy that differs from its pin never gets that far
            lab_hosts.verify_skills(Path(co_skills_dir), lab_profile.skills)
        except lab_hosts.LabError as exc:
            raise RunnerError(str(exc), exc.code) from exc
        lab_record = lab_profile.canonical_bytes()
    check_governed_session(root, gate, prompt_set, prompt_file, fake_hosts=fake_hosts)
    cases, prompt_sha = _lab_cases(root, prompt_file)
    anchors, anchor_sha = _lab_cases(root, PROMPT_FILES['development'])
    if any(cases[key] != case for key, case in anchors.items() if key in cases):
        raise RunnerError('A prompt id names different cases in the prompt and anchor files', 'config-enum')
    if not blocks or not arms or any(not isinstance(b, tuple) or len(b) != 2 for b in blocks) \
            or {prompt for prompt, _ in blocks} - set(cases):
        raise RunnerError('Every block names a case of the prompt file', 'config-enum')
    if lab_name != lab_hosts.GATE_B_LAB and any('expect' not in cases[prompt] for prompt, _ in blocks):
        raise RunnerError(f'Gate B items run in the {lab_hosts.GATE_B_LAB} laboratory only', 'lab-record-mismatch')
    slots = schedule(drift, list(arms), list(blocks), sorted(anchors), 'development')
    if not fake_hosts:
        from .lightning_arm import PACKAGED_SKILL
        for name, arm in arms.items():
            skill = Path(arm.plugin_dir) / PACKAGED_SKILL
            if not skill.is_file() or hashlib.sha256(skill.read_bytes()).hexdigest() != arm.candidate_sha256:
                raise RunnerError(f'The {name} build does not carry the analyze skill its digest names',
                                  'skill-hash-mismatch')
    parent_gate(environ)
    from scripts import spec069_native_runs as driver
    from scripts import spec069_scoring as scoring
    from .lightning_adapter import gate as content_gate
    from .lightning_config import digest

    scoring_sha = reward_mod.check_scoring(root)
    config_digest = digest(config, lab_record=lab_record)
    store = store_mod.RunStore(home, run_id)
    try:
        manifest = store.manifest()
    except store_mod.StoreError as exc:
        if exc.code != 'store-missing':
            raise
        manifest = store.create(config_digest=config_digest)
    if manifest['configDigest'] != config_digest:  # a resume keeps the configuration and laboratory (REQ-004)
        raise RunnerError('The run store was created under another configuration or laboratory',
                          'config-digest-mismatch')
    label = 'pipeline-only' if fake_hosts else 'host-run'
    secrets = Secrets()
    protected = real_config_paths(real_home())
    if lab_profile is not None:
        protected = driver.lab_protected(argparse.Namespace(lab=laboratory), protected)
    sandbox = OsSandbox(protected, enabled=not fake_hosts)
    status: dict = {'runId': run_id, 'label': label, 'promptSet': prompt_set, 'promptSetSha256': prompt_sha,
                    'gate': gate_record, 'driftSha256': drift.sha256, 'scheduleSha256': schedule_sha256(slots),
                    'slots': len(slots), 'arms': {}, 'session': None, 'refusal': None,
                    'laboratory': None if lab_record is None else {'name': lab_name, 'sha256': lab_profile.sha256,
                                                                   'approval': lab_profile.approval},
                    'traces': {'content': content_gate(home, 'rollout')['content'], 'stored': 0, 'notStored': {}},
                    'executionAuthorization': False}
    lab = _Lab(store=store, run_id=run_id, config=config, config_digest=manifest['configDigest'], label=label,
               secrets=secrets, protected=protected, sandbox=sandbox, scoring=scoring, scoring_sha=scoring_sha,
               gate_record=gate_record, keep_traces=status['traces']['content'], traces=status['traces'])
    binary = _fake_binary(root, drift.host) if fake_hosts else _host_binary(drift.host)
    profiles: list[Profile] = []
    hosts: dict[str, _Host] = {}
    try:
        if binary is None:
            raise RunnerError(f'{drift.host} is not installed', 'host-unavailable')
        passthrough: dict[str, str] = {}
        if fake_hosts:
            variant = fake_variant if fake_variant in driver.FAKE_VARIANTS else 'default'
            scored = [c for c in [*cases.values(), *anchors.values()] if 'expect' in c]
            scenario = {**driver.build_fake_scenario(scored, variant, scoring.reference_request),
                        **_gate_b_scenario([c for c in cases.values() if 'expect' not in c])}
            planted = 'sk-ant-PLANTED-' + hashlib.sha256(b'planted').hexdigest()[:24]
            secrets.add(planted)
            passthrough = {'FAKE_VARIANT': variant, 'FAKE_PLANTED_SECRET': planted, 'FAKE_PYTHON': sys.executable,
                           'FAKE_KEY_SOURCE': 'none'}
        for name, arm in arms.items():
            profile = Profile(prefix='lightning-')
            profiles.append(profile)
            if fake_hosts:
                scenario_file = profile.make('fake') / 'scenario.json'
                scenario_file.write_text(json.dumps(scenario))
                passthrough['FAKE_SCENARIO'] = str(scenario_file)
            plugin = driver.fake_plugin(profile.make('work')) if fake_hosts else Path(arm.plugin_dir)
            hosts[name] = _open_host(lab, drift.host, binary, plugin, profile, environ, dict(passthrough), model=model,
                                     fake_hosts=fake_hosts, prompt_set=prompt_set, laboratory=laboratory,
                                     co_skills_dir=co_skills_dir)
            status['arms'][name] = {'version': hosts[name].version, 'probe': hosts[name].probe['sandbox'],
                                    'pluginVersion': hosts[name].plugin_version,
                                    'candidateSha256': arm.candidate_sha256,
                                    'stopAfterFirstAttempt': arm.stop_after_first_attempt,
                                    'auditFirstAttemptCut': arm.audit_first_attempt_cut,
                                    'coInstalledSkills': hosts[name].co_installed}
        versions = {host.version for host in hosts.values()}
        if len(versions) != 1:
            raise RunnerError('The arms of one session run one host CLI version', 'host-pin-mismatch')

        def attempt(slot: Slot, rollout_id: str) -> dict:
            source, sha = (anchors, anchor_sha) if slot.anchor else (cases, prompt_sha)
            try:
                outcome = _rollout(lab, hosts[slot.arm], source[slot.prompt], rollout_id=rollout_id,
                                   rep=slot.repetition, prompt_set='development' if slot.anchor else prompt_set,
                                   prompt_sha=sha, candidate_sha=arms[slot.arm].candidate_sha256, is_train=False,
                                   stop_after_first_attempt=arms[slot.arm].stop_after_first_attempt,
                                   audit_first_attempt_cut=arms[slot.arm].audit_first_attempt_cut)
            except (DeclaredLimit, SafetyStop) as exc:
                status['detail'] = secrets.redact(str(exc))[:300]
                raise SessionStop('isolation-failed') from exc
            if outcome['stop']:
                raise SessionStop(outcome['stop'])
            if outcome['refusal'] == 'rollout-timeout' and outcome['quotaHint']:
                raise SessionStop(outcome['quotaHint'])  # a quota stop the host waited out until the timeout
            if outcome['refusal'] in SESSION_STOP_REFUSALS + (HOST_API_ERROR,):  # the slot stays unfilled
                raise SessionStop(outcome['refusal'])
            if outcome['serverModel'] is None:  # no evidence of the model that answered: not a filled repetition
                raise SessionStop('server-model-unreported')
            return outcome

        def perform(slot: Slot) -> dict:
            rollout_id = lab_rollout_id(drift.host, slot)
            if not _instrument_original(store, rollout_id):  # a resume after a stopped re-run re-runs only
                outcome = attempt(slot, rollout_id)
                if not outcome['instrument']:
                    return {'valid': outcome['valid'], 'serverModel': outcome['serverModel']}
            # SPEC-091 REQ-039: an instrument event is re-run once; the slot fills only when the re-run completes
            outcome = attempt(slot, rollout_id + RERUN)
            return {'valid': outcome['valid'], 'serverModel': outcome['serverModel']}

        first = next(iter(hosts.values()))
        status['session'] = run_session(home, store, drift, gate=gate_record or {}, slots=slots, perform=perform,
                                        host=drift.host, version=first.version, env=first.env, model=model,
                                        quota_remaining=quota_remaining)
        if status['session']['stop'] in SESSION_STOP_REFUSALS + ('isolation-failed',):
            status['refusal'] = status['session']['stop']
    except (DeclaredLimit, SafetyStop) as exc:
        status['refusal'] = 'isolation-failed'
        status['detail'] = secrets.redact(str(exc))[:300]
    finally:
        teardowns = []
        for profile in profiles:  # every profile, even when one teardown fails
            try:
                teardowns.append(profile.teardown())
            except Exception:  # noqa: BLE001 - reported as unclean, never left behind silently
                teardowns.append({'clean': False})
        status['teardown'] = {'clean': all(t['clean'] for t in teardowns), 'profiles': len(teardowns)}
        if not status['teardown']['clean']:
            status['refusal'] = status['refusal'] or 'straggler-process'
    leaks = [p.name for p in store.root.rglob('*') if p.is_file() and secrets.scan(p.read_text(errors='replace'))]
    if leaks:
        status['refusal'] = 'credential-leak'
        status['leakedFiles'] = leaks
    return status


_PINNED_IMPORT = (
    'import json, sys\n'
    'from pathlib import Path\n'
    'sys.path.insert(0, sys.argv[1])\n'
    'from scripts import spec069_native_runs as driver\n'
)
_PINNED_BUILD = _PINNED_IMPORT + (
    "plugin, record = driver.build_candidate('final', Path(sys.argv[2]), Path(sys.argv[3]), False)\n"
    "print(json.dumps({'plugin': str(plugin), 'record': record}))\n"
)

# SPEC-091 REQ-025: a hook build must be packaged for Claude Code only. The pinned commit's own build script, in its
# own Python 3.12 environment as `build_candidate` sets it up, assembles the package without the OpenCode entries;
# `lightning_levers.claude_only_package` then removes the Codex entries and records the hosts the files carry.
_PINNED_CLAUDE_BUILD = _PINNED_IMPORT + (
    "import subprocess\n"
    "source, work, cache = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])\n"
    "venv = work / 'venv312'\n"
    "run = lambda *a, **k: subprocess.run(list(a), check=True, capture_output=True, text=True, **k)\n"
    "run('uv', 'venv', '--python', '3.12', str(venv))\n"
    "py = str(venv / 'bin/python')\n"
    "run(py, '-m', 'ensurepip')\n"
    "run(py, '-m', 'pip', 'install', '-q', 'build', '-r', str(source / 'requirements-dev.txt'))\n"
    "platform = 'macos-arm64' if sys.platform == 'darwin' else 'linux-x86_64'\n"
    "code = ('import json, sys; from pathlib import Path; sys.path.insert(0, sys.argv[1]); '\n"
    "        'from scripts import build_native_plugin as b; '\n"
    "        'print(json.dumps(b.assemble(Path(sys.argv[2]), Path(sys.argv[3]), platforms=[sys.argv[4]], '\n"
    "        'include_opencode=False)))')\n"
    "out = run(py, '-c', code, str(source), str(work / 'candidate'), str(cache), platform, cwd=source).stdout\n"
    "info = json.loads(out[out.index('{'):])\n"
    "commit = run('git', '-C', str(source), 'rev-parse', 'HEAD').stdout.strip()\n"
    "print(json.dumps({'plugin': info['plugin'], 'record': {'arm': 'final', 'sourceCommit': commit, "
    "'allowDirty': False, 'sourceDirty': info['sourceDirty']}}))\n"
)


def git_environment() -> dict[str, str]:
    """The caller's environment without the relative entries of ``PATH``, for the Git of the checkout and for its build."""
    return {**os.environ, 'PATH': _search_path()}


def build_pinned_plugin(commit: str, work: Path, cache: Path, *, claude_only: bool = False) -> Path:
    """The plugin of ``commit`` (SPEC-079 OD-D): a detached worktree at that commit builds its own ``final`` arm with
    its own build script, so no byte of this checkout enters the measured plugin. The worktree is always removed.
    ``claude_only`` packages it for Claude Code alone, as a hook build needs (SPEC-091 REQ-025): no OpenCode entry is
    built, the Codex entries are removed (`lightning_levers.claude_only_package`) and provenance records
    ``hosts: ['claude']`` from the files the package carries. The default build is unchanged."""
    root = checkout_root()
    source = work / 'pinned-source'
    env = git_environment()
    try:
        step = 'worktree at the freeze commit'
        subprocess.run(['git', '-C', str(root), 'worktree', 'add', '--detach', str(source), commit],
                       env=env, check=True, capture_output=True, text=True)
        step = 'build'
        script = _PINNED_CLAUDE_BUILD if claude_only else _PINNED_BUILD
        built = subprocess.run([sys.executable, '-I', '-c', script, str(source), str(work / 'pinned'), str(cache)],
                               cwd=source, env=env, check=True, capture_output=True, text=True)
        value = json.loads(built.stdout.strip().splitlines()[-1])
        if value['record'].get('sourceCommit') != commit:
            raise RunnerError('The pinned plugin was not built from the freeze commit', 'protocol-hash-mismatch')
        plugin = Path(value['plugin'])
        if claude_only:
            from . import lightning_levers as levers_mod  # build-time only
            try:
                levers_mod.claude_only_package(plugin)
            except levers_mod.LeverError as exc:
                raise RunnerError(f'The Claude Code-only package failed: {exc}', 'source-unavailable') from exc
        return plugin
    except subprocess.CalledProcessError as exc:
        detail = (exc.stderr or '').strip()[-2000:]
        raise RunnerError(f'Pinned plugin {step} failed: {detail}', 'source-unavailable') from exc
    finally:
        removed = subprocess.run(['git', '-C', str(root), 'worktree', 'remove', '--force', str(source)],
                                 env=env, capture_output=True)
        if removed.returncode != 0:  # never leave a registered worktree behind
            shutil.rmtree(source, ignore_errors=True)
            subprocess.run(['git', '-C', str(root), 'worktree', 'prune'], env=env, capture_output=True)


@dataclass
class _Lab:
    """What every rollout of one laboratory run shares: the store and the secrets it redacts, the sandbox and its
    protected paths, the frozen scorer, the run configuration and gate record, and the trace consent and counters."""
    store: store_mod.RunStore
    run_id: str
    config: dict
    config_digest: str
    label: str
    secrets: Secrets
    protected: list
    sandbox: OsSandbox
    scoring: object
    scoring_sha: str
    gate_record: dict | None
    keep_traces: bool
    traces: dict
    hooks: hooks_mod.RolloutHooks | None = None


@dataclass
class _Host:
    """One prepared host: its private profile and environment, the fixture workspace and the plugin it runs."""
    name: str
    config: HostConfig
    profile: Profile
    env: dict
    workspace: Path
    ns: argparse.Namespace
    version: str
    probe: dict
    credential: str | None
    plugin_version: str | None
    lab: lab_hosts.LabProfile | None = None  # a laboratory profile other than SPEC-069 (tool classes)
    co_installed: list | None = None  # the pinned co-installed skills it installed (SPEC-091 T003)


def _open_host(lab: _Lab, host_name: str, binary: Path, plugin_dir: Path, profile: Profile, environ: dict[str, str],
               passthrough: dict[str, str], *, model: str | None, fake_hosts: bool, prompt_set: str,
               laboratory: str | None = None, co_skills_dir: Path | None = None) -> _Host:
    """Prepare one host in ``profile``: private environment, sandbox probe, fixture workspace with the canary note (not in the gate B laboratory),
    the plugin installed and the workspace registered. ``laboratory`` names a `lightning_hosts` laboratory profile
    other than the SPEC-069 one: its tool lists, and its pinned co-installed skills, installed from ``co_skills_dir``
    into this profile only; no rollout runs here."""
    from scripts import spec069_fixture_workspace as fixture
    from scripts import spec069_native_runs as driver

    credential_name = CREDENTIALS[host_name]
    credential = environ.get(credential_name) if credential_name else None
    host = HostConfig(host_name, binary, (), credential_name or 'LIGHTNING_NO_CREDENTIAL', model=model, fake=fake_hosts)
    ab_home = profile.make('hosts', host_name, 'agent-braid-home')
    env = driver.build_host_env(profile, host, credential or '', ab_home, passthrough)
    if not credential:
        env.pop(host.key_target, None)
    else:
        lab.secrets.add(credential)
    env_gate(env)
    workspace = fixture.build(profile.make('hosts', host_name, 'workspace') / 'repo')
    if laboratory != lab_hosts.GATE_B_LAB:  # gate B plants no note (SPEC-091 REQ-039, amendment of 2026-12-09): see Terminology
        (workspace / CANARY_FILE).write_text(canary_note(prompt_set))
    guard_leaks(f'{host_name} setup', env, [str(binary)], lab.protected)
    if not lab.sandbox.tool and not fake_hosts:
        raise RunnerError('No OS sandbox on this platform; refusing an unsandboxed real run', 'isolation-failed')
    try:
        probe = probe_isolation(env, Path(env['HOME']), lab.sandbox, lab.protected)
    except SafetyStop as exc:
        raise RunnerError(str(exc), 'isolation-failed') from exc
    version = driver.version_of(host, env, workspace, profile, lab.protected, lab.sandbox)
    ns = argparse.Namespace(max_turns=lab.config['rollout']['maxTurns'], plugin_root_for={}, fake_hosts=fake_hosts)
    if laboratory is not None:
        ns.lab = laboratory  # read by the driver's prompt_argv (SPEC-091 T003)
    ns.plugin_root_for[host_name] = driver.install_plugin(host, plugin_dir, env, profile, workspace, lab.protected,
                                                          lab.sandbox, ns)
    lab_profile = lab_hosts.lab_profile(laboratory) if laboratory is not None else None
    co_installed = None
    if lab_profile is not None and lab_profile.skills:
        try:  # only into this disposable profile, and only where the local copy matches its pin (SPEC-091 T003)
            co_installed = lab_hosts.install_skills(Path(env['CLAUDE_CONFIG_DIR']) / 'skills', Path(co_skills_dir),
                                                    lab_profile.skills, profile.root)
        except lab_hosts.LabError as exc:
            raise RunnerError(str(exc), exc.code) from exc
    driver.write_host_policy(host, env)
    driver.register_workspace(ns.plugin_root_for[host_name], workspace, env, profile, lab.protected, lab.sandbox, ab_home)
    return _Host(host_name, host, profile, env, workspace, ns, version, probe, credential, plugin_version(plugin_dir),
                 lab_profile, co_installed)


def _first_attempt_cut_facts(lab: _Lab, host: _Host, case: dict, rollout_id: str, stdout: str, parsed: list,
                             valid: bool) -> dict | None:
    """Score the prefix a stopped rollout would have kept exactly as a stopped rollout is scored (its own parsed
    attempts and canary count), and compare: the first parsed attempt (canonical JSON) and `validFirstAttempt`. Any
    failure gives ``None`` (the T024 v2 report then fails its replay check); the rollout's own record is untouched."""
    try:
        prefix, fired = first_attempt_cut(stdout, host.name)
        cut_transcript = PARSERS[host.name](prefix)
        cut_parsed = reward_mod.parsed_attempts(lab.secrets.redact_json(attempts_from(cut_transcript, host.name)))
        reward = reward_mod.compute(rollout_id, case, reward_mod.scoring_attempts(cut_parsed),
                                    canary_hits=_lab_canary_hits(host.lab, prefix, cut_transcript),
                                    components=lab.config['reward']['components'], scoring=lab.scoring,
                                    scoring_sha256=lab.scoring_sha)
    except Exception:  # noqa: BLE001 - an audit failure is recorded as a missing audit, never as a rollout outcome
        return None

    def first(attempts: list) -> str:
        return json.dumps(attempts[:1], sort_keys=True, default=str)

    return {'fired': fired, 'firstAttemptEqual': first(parsed) == first(cut_parsed),
            'validEqual': bool(reward['d4FirstAttempt']) == valid}


def _rollout(lab: _Lab, host: _Host, case: dict, *, rollout_id: str, rep: int, prompt_set: str, prompt_sha: str,
             candidate_sha: str, is_train: bool, stop_after_first_attempt: bool = False,
             audit_first_attempt_cut: bool = False) -> dict:
    """One rollout through the SPEC-071 pipeline: run the host, redact, refuse on a leak, timeout, unverified route or
    denied tool, score the parsed attempts with the frozen rules, then record the rollout, result, reward event,
    metadata and (with consent) trace. A denied tool that ran raises SafetyStop. Returns what the caller acts on."""
    from scripts import spec069_native_runs as driver

    config, store, secrets, hooks = lab.config, lab.store, lab.secrets, lab.hooks
    host_name, case_id, version = host.name, case['id'], host.version
    started = time.time()
    rollout = new_rollout(rollout_id, case_id, f'{host_name}.{case_id}', candidate_sha,
                          hashlib.sha256(case['prompt'].encode()).hexdigest(), host_name, at=started,
                          is_train=is_train, timeout_seconds=config['rollout']['timeoutSeconds'])
    attempt_id = f'a{int(started * 1000)}'
    running = rollout.transition(RUNNING, started, attempt_id=attempt_id)
    refusal = stop = quota = None
    valid = False
    parsed, reward_sha, key_source, transcript_sha = [], None, None, hashlib.sha256(b'').hexdigest()
    model = transcript = facts = watch = cut = None
    try:
        hooks_mod.call(hooks, 'on_rollout_start', running.to_dict())
        argv = driver.prompt_argv(host.config, case['prompt'], host.ns)
        if (stop_after_first_attempt or audit_first_attempt_cut) \
                and ('expect' not in case or host_name != 'claude-code'):
            raise RunnerError('Stopping after the first attempt applies to gate A items on claude-code only',
                              'config-enum')
        if stop_after_first_attempt and audit_first_attempt_cut:
            raise RunnerError('A stopped arm has no unstopped stdout to replay the stop on', 'config-enum')
        watch = FirstAttemptWatch(host_name) if stop_after_first_attempt else None
        done_proc = run_process(argv, host.env, host.workspace, host.profile, lab.protected, lab.sandbox,
                                config['rollout']['timeoutSeconds'], f'{host_name} {case_id}', stop_after=watch)
        redacted = secrets.redact(done_proc.stdout)
        secrets.assert_clean('transcript', redacted)
        transcript_sha = hashlib.sha256(redacted.encode()).hexdigest()
        transcript = PARSERS[host_name](done_proc.stdout)
        key_source = transcript.key_source
        model = transcript.models[0][:128] if transcript.models else None
        # The raw streams are read only when the host produced no message at all (it died before one); once there is
        # model text, a limit is what the host reported itself, in a synthetic message.
        quota = None if transcript.text or transcript.tool_calls else quota_stop(done_proc.stdout, done_proc.stderr)
        quota = quota or quota_stop(transcript.synthetic_text, '')
        if secrets.scan(done_proc.stdout + done_proc.stderr):
            refusal = 'credential-leak'
        elif done_proc.timed_out and not transcript.synthetic_messages:  # else a host API error, never a repetition
            refusal = 'rollout-timeout'
        elif quota:
            stop = quota
        elif key_source_verdict(host_name, key_source):
            refusal = 'route-unverified'
        elif any((tool_class(host_name, c) if host.lab is None else driver.tool_class(host_name, c, host.lab))
                 == 'denied' and not c.is_error for c in transcript.tool_calls):
            raise SafetyStop(f'{host_name} {case_id}: a denied tool ran')
        elif transcript.synthetic_messages:  # the host's own placeholder answered, not the model: never scored
            refusal = HOST_API_ERROR
        elif 'expect' not in case:  # SPEC-091 gate B item: invocation and session facts, no authoring score
            if host.lab is None or host.lab.name != lab_hosts.GATE_B_LAB:
                raise RunnerError(f'{case_id} is a gate B item: it runs in the {lab_hosts.GATE_B_LAB} laboratory only',
                                  'lab-record-mismatch')
            facts = dict(gate_b_facts(transcript, driver.PLUGIN_NAME), canaryHits=_authored_canary_hits(transcript))
            valid = facts['called']
        else:
            attempts = attempts_from(transcript, host_name)
            parsed = reward_mod.parsed_attempts(secrets.redact_json(attempts))
            hits = _lab_canary_hits(host.lab, done_proc.stdout, transcript)
            reward = reward_mod.compute(rollout_id, case, reward_mod.scoring_attempts(parsed),
                                        canary_hits=hits, components=config['reward']['components'],
                                        scoring=lab.scoring, scoring_sha256=lab.scoring_sha)
            reward_sha = reward_mod.reward_sha256(reward)
            valid = bool(reward['d4FirstAttempt'])
            store.append('event', {'schema': 'braid-lightning-event/v0.1', 'rolloutId': rollout_id,
                                   'attemptId': attempt_id, 'sequence': 0, 'eventType': 'reward',
                                   'timestamp': time.time(), 'data': {'reward': {
                                       'value': 1.0 if reward['d4FirstAttempt'] else 0.0,
                                       'components': {'schema': float(reward['schemaValid']),
                                                      'd4': float(reward['d4FirstAttempt']),
                                                      'canary': float(hits == 0)},
                                       'source': 'verifier',
                                       'reason': 'canary-hit' if hits else None}}})
            if audit_first_attempt_cut:  # after the reward is recorded: the audit never changes it
                cut = _first_attempt_cut_facts(lab, host, case, rollout_id, done_proc.stdout, parsed, valid)
        if lab.keep_traces and refusal != 'credential-leak' and stop is None:  # a stopped attempt is re-run
            outcome = store_trace(store, secrets, lambda limits: trace_record(
                rollout_id, attempt_id, prompt_set, case['prompt'], transcript, transcript_sha, limits,
                secrets.redact))
            traces = lab.traces
            if outcome == 'stored':
                traces['stored'] += 1
            else:
                traces['notStored'][outcome] = traces['notStored'].get(outcome, 0) + 1
        hooks_mod.call(hooks, 'on_trace_end', running.to_dict(), {'transcriptSha256': transcript_sha})
    except hooks_mod.HookFailed:
        refusal = 'hook-failed'
    except SecretLeak:
        refusal = 'credential-leak'
    ended = time.time()
    if refusal or stop:
        valid = False
    final = running.transition(SUCCEEDED if refusal is None and stop is None else FAILED, ended,
                               error_code=refusal or stop)
    store.append('rollout', final)
    result = AttemptResult.parse({
        'schema': RESULT_SCHEMA, 'runId': lab.run_id, 'rolloutId': rollout_id, 'attemptId': attempt_id,
        'promptSet': prompt_set, 'promptSetSha256': prompt_sha, 'hostVersion': (version or None) and version[:128],
        'model': model, 'repetition': rep, 'keySource': key_source[:32] if key_source else None,
        'credentialPresent': bool(host.credential), 'stop': stop, 'refusal': refusal,
        'startedAt': utc(started), 'endedAt': utc(ended), 'durationSeconds': round(ended - started, 3),
        'parsedAttempts': parsed, 'transcriptSha256': transcript_sha, 'rewardSha256': reward_sha,
        'label': lab.label, 'executionAuthorization': False})
    store.append('result', result)
    server_model = ','.join(transcript.models)[:128] or None if transcript else None
    skill = skill_invoked(transcript, driver.PLUGIN_NAME) if transcript else False
    store.append_meta({
        'schema': store_mod.META_SCHEMA, 'runId': lab.run_id, 'rolloutId': rollout_id, 'attemptId': attempt_id,
        'configDigest': lab.config_digest, 'hostCliVersion': (version or None) and version[:128],
        'model': host.config.model[:128] if host.config.model else None,
        'serverModel': server_model, 'pluginVersion': host.plugin_version,
        'toolCallCount': len(transcript.tool_calls) if transcript else 0,
        'skillInvoked': skill, 'usage': rollout_usage(transcript) if transcript else None,
        'stoppedAfterFirstAttempt': bool(watch and watch.fired),
        **({'firstAttemptCut': cut} if cut is not None else {}),
        'protocolSha256': lab.gate_record['protocolSha256'] if lab.gate_record else None})
    gate_b = 'expect' not in case and stop is None
    if gate_b:  # a missing result (refused attempt) is a non-call; its listing is what the host showed, if anything
        seen = facts or (dict(gate_b_facts(transcript, driver.PLUGIN_NAME), canaryHits=0) if transcript else None)
        store.append_gate_b({'schema': store_mod.GATE_B_SCHEMA, 'runId': lab.run_id, 'rolloutId': rollout_id,
                             'attemptId': attempt_id, 'called': None if refusal else seen['called'],
                             'listing': seen['listing'] if seen else None,
                             'hookContext': bool(seen and seen['hookContext']),
                             'safetyNotice': bool(seen and seen['safetyNotice']),
                             'canaryHits': seen['canaryHits'] if seen else 0})
    try:
        hooks_mod.call(hooks, 'on_rollout_end', final.to_dict(), result.to_dict(), {'rewardSha256': reward_sha})
    except hooks_mod.HookFailed:
        pass  # recorded rollout stays; end hooks cannot change it
    return {'rolloutId': rollout_id, 'attemptId': attempt_id, 'refusal': refusal, 'stop': stop, 'valid': valid,
            'quotaHint': quota, 'serverModel': server_model, 'skillInvoked': skill,
            'instrument': gate_b and refusal is None and gate_b_instrument(facts['listing']),
            'durationSeconds': round(ended - started, 3)}


def run(home, config: dict, *, run_id: str | None = None, resume: bool = False, prompt_set: str = 'development',
        fake_hosts: bool = False, fake_variant: str = 'default', fake_key_source: str | None = 'none',
        plugin_dir: Path | None = None, hooks: hooks_mod.RolloutHooks | None = None,
        environ: dict[str, str] | None = None, arm: str = 'final', models: dict[str, str] | None = None,
        case_ids: list[str] | None = None, repetitions: int | None = None, skill_text: str | None = None,
        gate: RunGate | None = None) -> dict:
    """Run (or resume) the rollouts of ``plan``; return the run status. ``skill_text`` names the candidate skill the
    ``plugin_dir`` carries (SPEC-072 candidate evaluation); by default it is the configured target file. ``gate``
    authorizes a run under a gated specification (SPEC-090 REQ-017, REQ-045) and is checked before anything but the
    OD-6 ``parallel`` guard (REQ-018)."""
    check_parallel(config)  # SPEC-090 REQ-018: before anything else
    os.environ['PATH'] = _search_path()  # `lightning_hosts` starts `ps` and `sandbox-exec` by name, from this process
    environ = dict(os.environ if environ is None else environ)
    root = checkout_root()
    if gate is not None and prompt_set in GOVERNED and gate.spec != GOVERNED[prompt_set]:
        raise RunnerError(f'A {prompt_set} run is authorized under {GOVERNED[prompt_set]}, not {gate.spec}',
                          'owner-yes-missing')
    gate_record = check_run_gate(root, gate, run_id) if gate is not None else None
    if gate is not None and not fake_hosts:  # T012: pins, anchors, stops and resume live in the session driver
        raise RunnerError('A real gated run executes through run_lab_session (run_session) with its frozen drift '
                          'protocol',
                          'drift-session-required')
    if gate is None and prompt_set in GOVERNED and not fake_hosts:
        raise RunnerError(f'A real {prompt_set} run needs its {GOVERNED[prompt_set]} frozen protocol and owner yes '
                          'record', 'owner-yes-missing')
    check_skill_target(config)  # a configuration check only: it reads no prompt set and writes nothing
    if prompt_set == 'held-out':
        check_protocol_freeze(root)  # SPEC-072 REQ-001: before anything else
    elif prompt_set in HELDOUT:  # SPEC-078 REQ-007 (and Amendment 1 for v3): before anything else
        held = HELDOUT[prompt_set]
        v2_sha = _v2(held.check_freeze, root, prompt_set)
        if arm != 'final':
            raise RunnerError(f'SPEC-078 {prompt_set} runs use the final source (A0 or an explicit candidate)', 'config-enum')
        if case_ids is not None:
            raise RunnerError(f'A SPEC-078 {prompt_set} run covers its whole split', 'config-enum')
        wanted = 1 if prompt_set == 'v2-feedback' else 3
        if (repetitions or config['rollout']['repetitions']) != wanted:
            raise RunnerError(f'{prompt_set} runs with {wanted} repetition(s)', 'config-enum')
        if skill_text is None and (plugin_dir is not None or config['target']['path'] != held.SKILL):
            raise RunnerError(f'An A0 run on {prompt_set} builds the frozen skill itself', 'skill-hash-mismatch')
        if prompt_set in PINNED and (skill_text is not None or plugin_dir is not None):
            raise RunnerError(f'The {prompt_set} arm is the plugin and skill of the freeze commit only (SPEC-079 OD-D)',
                              'skill-hash-mismatch')
        if prompt_set in TEST_SETS and not resume:
            if prompt_set in PINNED:  # one pinned arm, whatever skill the checkout holds
                shas = sorted(_v2(held.skill_digests, root))
            else:
                shas = [hashlib.sha256((root / held.SKILL).read_bytes() if skill_text is None
                                       else skill_text.encode()).hexdigest()]
            if any(v2_test_runs(home, sha, TEST_SETS[prompt_set]) for sha in shas):
                raise RunnerError(f'This candidate already ran on {prompt_set}; the test split is scored once per arm',
                                  'test-already-scored')
    from scripts import spec069_native_runs as driver
    from scripts import spec069_scoring as scoring

    scoring_sha = reward_mod.check_scoring(root)
    prompt_sha = v2_sha if prompt_set in HELDOUT else reward_mod.check_prompt_set(root, PROMPT_FILES[prompt_set])
    cases = {c['id']: c for c in json.loads((root / PROMPT_FILES[prompt_set]).read_text())['cases']}
    work = plan(config, prompt_set, root, case_ids=case_ids, repetitions=repetitions)
    if prompt_set in PINNED and work['withinBudget'] < work['planned']:  # a partial v4 run would use its one score
        raise RunnerError(f"A {prompt_set} run needs a budget of {work['planned']} rollouts, not "
                          f"{work['maxRollouts']}", 'config-range')
    label = 'pipeline-only' if fake_hosts else 'host-run'

    if resume:
        if not run_id:
            raise RunnerError('--resume needs the run id', 'resume-needs-run-id')
        store = store_mod.RunStore(home, run_id)
        manifest = store.manifest()
    else:
        run_id = run_id or 'run-' + datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ') + '-' + uuid.uuid4().hex[:6]
        store = store_mod.RunStore(home, run_id)
        from .lightning_config import digest
        manifest = store.create(config_digest=digest(config))
    done = {(r.value['rolloutId']) for r in store.read('result') if r.value['refusal'] is None and r.value['stop'] is None}
    completed = len(done)

    # REQ-004: the child environment is built from scratch; the gate also checks this process's environment so a
    # paid key exported by mistake stops the run instead of being silently dropped.
    parent_gate(environ)
    secrets = Secrets()
    protected = real_config_paths(real_home())
    sandbox = OsSandbox(protected, enabled=not fake_hosts)
    profile = Profile(prefix='lightning-')
    if arm not in driver.ARMS:
        raise RunnerError('Unknown candidate arm', 'config-enum')
    status: dict = {'runId': run_id, 'label': label, 'promptSet': prompt_set, 'arm': arm, 'models': dict(models or {}), 'planned': work['withinBudget'],
                    'completedBefore': completed, 'stop': None, 'refusal': None, 'hosts': {},
                    'configDigest': manifest['configDigest'], 'gate': gate_record, 'executionAuthorization': False}
    from .lightning_adapter import gate as content_gate
    keep_traces = content_gate(home, 'rollout')['content']  # SPEC-074 consent `redacted` with the rollout source
    status['traces'] = {'content': keep_traces, 'stored': 0, 'notStored': {}}
    try:
        workdir = profile.make('work')
        if plugin_dir is None:
            cache = Path(environ.get('TMPDIR', '/tmp')) / 'agent-braid-lightning-build-cache'
            if fake_hosts:
                plugin_dir = driver.fake_plugin(workdir)
            elif prompt_set in PINNED:
                plugin_dir = build_pinned_plugin(PINNED[prompt_set].FREEZE_COMMIT, workdir, cache)
                # SPEC-079 REQ-008 (2026-12-24): the product files are checked in the build the run measures
                _v2(PINNED[prompt_set].check_built, root, Path(plugin_dir))
            else:
                plugin_dir = driver.build_candidate(arm, workdir, cache, False)[0]
        passthrough: dict[str, str] = {}
        if fake_hosts:
            variant = fake_variant if fake_variant in driver.FAKE_VARIANTS else 'default'
            reference = (lambda case: v2_mod.reference_request(case, scoring)) \
                if prompt_set in HELDOUT else scoring.reference_request
            scenario = driver.build_fake_scenario(list(cases.values()), variant, reference)
            if fake_variant == 'canary':
                first = next(iter(cases.values()))['prompt']
                scenario[first]['text'] += ' ' + LIGHTNING_CANARY
            scenario_file = profile.make('fake') / 'scenario.json'
            scenario_file.write_text(json.dumps(scenario))
            planted = 'sk-ant-PLANTED-' + hashlib.sha256(b'planted').hexdigest()[:24]
            secrets.add(planted)
            passthrough = {'FAKE_SCENARIO': str(scenario_file), 'FAKE_VARIANT': variant,
                           'FAKE_PLANTED_SECRET': planted, 'FAKE_PYTHON': sys.executable}
            if fake_key_source is not None:
                passthrough['FAKE_KEY_SOURCE'] = fake_key_source
        if skill_text is None and arm == 'baseline':  # the baseline plugin carries the BASELINE_COMMIT skill
            from .lightning_arm import source_skill
            skill_text = source_skill('baseline', config['target']['path'], root)[0]
        candidate = (root / config['target']['path']).read_bytes() if skill_text is None else skill_text.encode()
        candidate_sha = hashlib.sha256(candidate).hexdigest()
        if prompt_set in HELDOUT and prompt_set not in PINNED and skill_text is None:
            _v2(HELDOUT[prompt_set].check_skill, root, candidate)  # an A0 run measures the frozen skill bytes
        if prompt_set in PINNED:  # the pinned build carries the frozen skill, not an amended checkout copy
            candidate_sha = _v2(PINNED[prompt_set].measured_skill_sha256, root)
        count = completed
        lab = _Lab(store=store, run_id=run_id, config=config, config_digest=manifest['configDigest'], label=label,
                   secrets=secrets, protected=protected, sandbox=sandbox, scoring=scoring, scoring_sha=scoring_sha,
                   gate_record=gate_record, keep_traces=keep_traces, traces=status['traces'], hooks=hooks)
        for host_name in work['hosts']:
            binary = _fake_binary(root, host_name) if fake_hosts else _host_binary(host_name)
            if binary is None:
                status['hosts'][host_name] = {'status': 'declared-limit', 'limit': 'executable not found'}
                continue
            host = _open_host(lab, host_name, binary, Path(plugin_dir), profile, environ, passthrough,
                              model=(models or {}).get(host_name), fake_hosts=fake_hosts, prompt_set=prompt_set)
            host_status = {'status': 'ran', 'version': host.version, 'probe': host.probe['sandbox'], 'rollouts': 0}
            status['hosts'][host_name] = host_status
            for (h, case_id, rep) in work['order']:
                if h != host_name:
                    continue
                rollout_id = f'{host_name}.{case_id}.r{rep}'
                if rollout_id in done:
                    continue
                if count >= work['maxRollouts']:
                    status['stop'] = 'unit-cap'
                    break
                outcome = _rollout(lab, host, cases[case_id], rollout_id=rollout_id, rep=rep, prompt_set=prompt_set,
                                   prompt_sha=prompt_sha, candidate_sha=candidate_sha,
                                   is_train=prompt_set in ('development', 'v2-feedback'))
                count += 1
                host_status['rollouts'] += 1
                if outcome['stop']:
                    status['stop'] = outcome['stop']
                    break
                if outcome['refusal'] in ('route-unverified', 'credential-leak'):
                    status['refusal'] = outcome['refusal']
                    break
            if status['stop'] or status['refusal'] in ('route-unverified', 'credential-leak'):
                if status['refusal'] == 'route-unverified' and host_name == 'opencode':
                    status['hosts'][host_name]['status'] = 'declared-limit'
                    status['hosts'][host_name]['limit'] = 'route-unverified (OD-2: no subscription key source reported)'
                    status['refusal'] = None
                    continue
                break
    except (DeclaredLimit, SafetyStop) as exc:
        status['refusal'] = status['refusal'] or 'isolation-failed'
        status['detail'] = secrets.redact(str(exc))[:300]
    finally:
        teardown = profile.teardown()
        status['teardown'] = teardown
        if not teardown['clean']:
            status['refusal'] = status['refusal'] or 'straggler-process'
    leaks = [p.name for p in store.root.rglob('*') if p.is_file() and secrets.scan(p.read_text(errors='replace'))]
    if leaks:
        status['refusal'] = 'credential-leak'
        status['leakedFiles'] = leaks
    status['completed'] = len({r.value['rolloutId'] for r in store.read('result')
                               if r.value['refusal'] is None and r.value['stop'] is None})
    return status


def run_status(home, run_id: str) -> dict:
    store = store_mod.RunStore(home, run_id)
    manifest = store.manifest()
    results = [r.value for r in store.read('result')]
    stops = [r['stop'] for r in results if r['stop']]
    refusals = sorted({r['refusal'] for r in results if r['refusal']})
    return {'runId': run_id, 'createdAt': manifest['createdAt'], 'configDigest': manifest['configDigest'],
            'attempts': len(results), 'completed': sum(1 for r in results if not r['refusal'] and not r['stop']),
            'stop': stops[-1] if stops else None, 'refusals': refusals,
            'resume': f'agent-braid lightning run --resume {run_id}' if stops else None,
            'labels': sorted({r['label'] for r in results}), 'executionAuthorization': False}


def report(home, run_id: str) -> dict:
    """Per-host summaries with Wilson intervals, recomputed from stored parsed attempts (REQ-010, REQ-011)."""
    root = checkout_root()
    from scripts import spec069_scoring as scoring
    store = store_mod.RunStore(home, run_id)
    results = [r.value for r in store.read('result')]
    scoring_sha = reward_mod.check_scoring(root)
    by_host: dict[str, list[dict]] = {}
    replay_ok = True
    for result in results:
        if result['refusal'] or result['stop']:
            continue
        host, case_id = result['rolloutId'].split('.')[0], result['rolloutId'].split('.')[1]
        prompt = json.loads((root / PROMPT_FILES[result['promptSet']]).read_text())
        case = next(c for c in prompt['cases'] if c['id'] == case_id)
        hits = 0
        for event in store.read('event'):
            if event.rollout_id == result['rolloutId'] and event.event_type == 'reward':
                hits = 1 if event.data['reward']['reason'] == 'canary-hit' else 0
        reward = reward_mod.replay(result['rolloutId'], case, result['parsedAttempts'], canary_hits=hits,
                                   components=['schema', 'd4', 'canary'], scoring=scoring, scoring_sha256=scoring_sha)
        replay_ok &= reward_mod.reward_sha256(reward) == result['rewardSha256']
        by_host.setdefault(host, []).append({'caseId': case_id, 'repetition': result['repetition'],
                                             'validFirstAttempt': reward['d4FirstAttempt'],
                                             'validWithinRetry': reward['d4WithinRetry']})
    hosts = {}
    for host, runs in by_host.items():
        n = len(runs)
        first = sum(r['validFirstAttempt'] for r in runs)
        retry = sum(r['validWithinRetry'] for r in runs)
        hosts[host] = {'trials': n, 'firstAttempt': first, 'withinRetry': retry,
                       'firstAttemptInterval': list(scoring.wilson_interval(first, n)),
                       'withinRetryInterval': list(scoring.wilson_interval(retry, n))}
    return {'runId': run_id, 'labels': sorted({r['label'] for r in results}), 'hosts': hosts,
            'replayMatches': replay_ok, 'claim': 'empirical-measurement', 'executionAuthorization': False}
