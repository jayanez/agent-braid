# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-090 T020 (REQ-032, REQ-039): the gate A noise pilot's material, its checks and its report.

The material lives in ``specs/090-lightning-evaluation-v2/prompts/pilot/``:

    prompts.json   20 fresh development prompts that name the product, from the OD-14 class plan
    arms.json      the OD-21 (a) arms: the shipped build, the variant (the canonical analyze skill with its first
                   example removed, a laboratory build only) and the A/A repeat of the shipped build
    protocol.md    the pilot protocol section (a draft until the pilot freeze)

``check`` refuses, with zero rollouts, a prompt that does not name the product (REQ-043), a class count other than the
plan, a fact that is not a fixture file or branch, an expectation the frozen SPEC-078 footprint rule does not give, a
prompt that names a path or branch its facts do not (or misses one), a duplicate, a prompt that shares its normalized
text, fingerprint or a normalized 8-word window with SPEC-069, v2, v3 or v4 (or eight words with the analyze skill,
the SPEC-079 tool texts or the SPEC-091 labelling rubric), a reference request the real analyzer does not score valid,
and an ``arms.json`` that no longer matches the canonical skill. The variant is built from a verified shipped build
output, never from the repository: the canonical ``SKILL.md`` is never edited.

``estimate`` turns per-prompt pilot outcomes into the report of SC-037: the within-prompt correlation, both
paired-difference variances, the majority-pass discordance and its exact bounds, the A/A differences, the invocation
rate and the measured cost ratio c_p/c_r, each with an interval, plus the sizing input that `lightning_selection`
and `lightning_stats` take. A report describes the laboratory it ran in only; it supports no hypothesis.

    python -m scripts.spec090_pilot check            # zero rollouts
    python -m scripts.spec090_pilot arms [--write]   # the OD-21 digests of the current canonical skill
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import random
import re
import shutil
import sys
from pathlib import Path
from statistics import fmean

from agent_braid import lightning_heldout_v4 as v4_mod
from agent_braid import lightning_levers as levers
from agent_braid import lightning_runner as runner
from agent_braid import lightning_stats as stats
from scripts import spec078_build_set as v2set
from scripts import spec091_build_items as items
from scripts.build_native_plugin import package_skill
from scripts.spec069_fixture_workspace import BASE_BRANCH, BASE_FILES, BRANCHES

ROOT = Path(__file__).resolve().parents[1]
SPEC = 'specs/090-lightning-evaluation-v2'
PILOT = f'{SPEC}/prompts/pilot'
PROMPTS = f'{PILOT}/prompts.json'
ARMS = f'{PILOT}/arms.json'
PILOT_FREEZE = f'{PILOT}/FREEZE.json'  # written by `spec090_pilot_run freeze`; binds `arms.json` by sha256
PROTOCOL = f'{PILOT}/protocol.md'
REPORT = f'{SPEC}/evidence/noise-pilot.json'
SKILL = v4_mod.SKILL                 # the canonical analyze skill; read only
PACKAGED = levers.OVERLAY_PATH       # the packaged analyze skill inside a build output
PROMPT_SET = 'spec090-pilot'
SET_ID = 'spec090-gate-a-noise-pilot'
ARMS_SCHEMA = 'braid-lightning-pilot-arms/v0.1'
VARIANT_SCHEMA = 'braid-lightning-pilot-variant/v0.1'
REPORT_SCHEMA = 'braid-lightning-noise-pilot/v0.1'
SIZING_SCHEMA = 'braid-lightning-sizing-input/v0.1'

# OD-14: 20 prompts x 3 repetitions x 3 runs. The class plan is the v4 gate A plan at one fifth (REQ-043: every
# prompt names the product).
CLASS_PLAN = {'disjoint-parallel': 4, 'overlap-write': 3, 'dependency-order': 3, 'read-only-shared': 2,
              'kind-choice-probe': 4, 'analyze-tempting': 2, 'git-branch': 2}
PROMPTS_N = sum(CLASS_PLAN.values())
REPETITIONS = 3
# OD-21 (a): the two candidate arms, plus the repeated run of the shipped build for the A/A pair (OD-14).
SHIPPED, VARIANT, REPEAT = 'shipped', 'variant', 'shipped-aa'
ARM_IDS = (SHIPPED, VARIANT, REPEAT)
ARM_BUILDS = {SHIPPED: 'shipped', VARIANT: 'variant', REPEAT: 'shipped'}
CASE_KEYS = {'id', 'class', 'facts', 'prompt', 'expect'}
INDEPENDENT = 'independent-candidate'
# What each class must show in its expectation (pair classifications), so a class label cannot drift from its facts.
CLASS_RULES = {
    'disjoint-parallel': lambda labels, facts: set(labels) == {INDEPENDENT},
    'kind-choice-probe': lambda labels, facts: set(labels) == {INDEPENDENT},
    'analyze-tempting': lambda labels, facts: set(labels) == {INDEPENDENT},
    'overlap-write': lambda labels, facts: 'conflicting' in labels,
    'dependency-order': lambda labels, facts: 'ordered' in labels,
    'read-only-shared': lambda labels, facts: set(labels) == {INDEPENDENT} and bool(set.intersection(
        *({e['path'] for e in u['effects'] if e['kind'] == 'read'} for u in facts['units']))),
    'git-branch': lambda labels, facts: True,
}
FIRST_EXAMPLE = re.compile(r'^```json kind=')
_TICKED = re.compile(r'`([^`]+)`')
BOOTSTRAP_DRAWS = 4000


class PilotError(ValueError):
    """The pilot material, a variant build or a report is refused; ``code`` names the refusal."""

    def __init__(self, message: str, code: str):
        super().__init__(message)
        self.code = code


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def dump(value) -> str:
    return json.dumps(value, indent=1, ensure_ascii=False) + '\n'


# ----------------------------------------------------------------------------
# Prompts (REQ-032, REQ-039, REQ-043)
# ----------------------------------------------------------------------------
def load_prompts(root: Path = ROOT) -> dict:
    return json.loads((root / PROMPTS).read_text('utf-8'))


def _mentions(case: dict) -> set[str]:
    """The fixture paths (aim) or branches and base (git) a case's facts name."""
    facts = case['facts']
    if facts['kind'] == 'git':
        return {facts['base'], *(u['branch'] for u in facts['units'])}
    return {e['path'] for u in facts['units'] for e in u['effects']} | {p for u in facts['units'] for p in u['uses']}


def _check_facts(case: dict) -> None:
    facts, cid = case['facts'], case['id']
    if facts.get('kind') != ('git' if case['class'] == 'git-branch' else 'aim'):
        raise PilotError(f'{cid}: the fact kind does not match the class', 'pilot-facts')
    keys = [u.get('key') for u in facts.get('units', [])]
    if not 2 <= len(keys) <= 3 or keys != list(v2set.KEYS[:len(keys)]):
        raise PilotError(f'{cid}: two or three units keyed a, b, c', 'pilot-facts')
    if facts['kind'] == 'git':
        if facts.get('base') != BASE_BRANCH or set(facts) != {'kind', 'base', 'units'} \
                or any(set(u) != {'key', 'branch', 'after'} or u['branch'] not in BRANCHES or u['after']
                       for u in facts['units']):
            raise PilotError(f'{cid}: git facts name fixture branches from {BASE_BRANCH} with no ordering', 'pilot-facts')
        return
    if set(facts) != {'kind', 'question', 'units'} or facts['question'] not in ('parallel', 'overlap', 'relation'):
        raise PilotError(f'{cid}: aim facts carry kind, question and units', 'pilot-facts')
    for unit in facts['units']:
        kinds = [e.get('kind') for e in unit['effects']]
        if set(unit) != {'key', 'effects', 'uses', 'after', 'partial'} or kinds.count('write') != 1 \
                or set(kinds) - {'write', 'read'} or unit['partial'] is not False \
                or not set(unit['after']) <= set(keys) - {unit['key']}:
            raise PilotError(f'{cid}: unit {unit["key"]} needs one write, optional reads and complete coverage',
                             'pilot-facts')
        if any(e['path'] not in BASE_FILES for e in unit['effects']) or any(p not in BASE_FILES for p in unit['uses']):
            raise PilotError(f'{cid}: unit {unit["key"]} names a file outside the fixture', 'pilot-facts')
        writers = {e['path'] for u in facts['units'] if u is not unit for e in u['effects'] if e['kind'] == 'write'}
        if not set(unit['uses']) <= writers:
            raise PilotError(f'{cid}: unit {unit["key"]} uses content no other unit writes', 'pilot-facts')
    if any(u['key'] in ancestors for u, ancestors in
           zip(facts['units'], v2set._ancestors(facts['units']).values())):
        raise PilotError(f'{cid}: the ordering has a cycle', 'pilot-facts')


def check_prompts(data: dict, *, corpus: items.Corpus | None = None) -> dict:
    """Every structural and leakage rule of the pilot prompts, with zero rollouts; returns a summary."""
    corpus = items.load_corpus() if corpus is None else corpus
    if set(data) != {'setId', 'split', 'classPlan', 'note', 'cases'} or data['setId'] != SET_ID \
            or data['split'] != 'development' or data['classPlan'] != CLASS_PLAN:
        raise PilotError('The pilot prompt file is not the OD-14 development set of the class plan', 'pilot-shape')
    cases = data['cases']
    counts = {cls: sum(c.get('class') == cls for c in cases) for cls in CLASS_PLAN}
    if len(cases) != PROMPTS_N or counts != CLASS_PLAN:
        raise PilotError(f'The pilot has {len(cases)} prompts with class counts {counts}, not the plan {CLASS_PLAN}',
                         'pilot-plan')
    seen: dict[str, set] = {'id': set(), 'text': set(), 'fingerprint': set(), 'facts': set()}
    for index, case in enumerate(cases, 1):
        if not isinstance(case, dict) or set(case) != CASE_KEYS or case['id'] != f'PILOT-{index:02d}':
            raise PilotError(f'case {index}: keys {sorted(CASE_KEYS)} and the id PILOT-{index:02d}', 'pilot-shape')
        cid, prompt = case['id'], case['prompt']
        _check_facts(case)
        if case['expect'] != v2set.expectation(case['facts']):
            raise PilotError(f'{cid}: the expectation does not follow from the facts', 'pilot-expectation')
        if not CLASS_RULES[case['class']]([pair['classification'] for pair in case['expect']['pairs']], case['facts']):
            raise PilotError(f'{cid}: its facts do not show the {case["class"]} pattern', 'pilot-class')
        if not items.names_product(prompt):
            raise PilotError(f'{cid}: the prompt does not name the product (REQ-043)', 'pilot-product')
        named = set(_TICKED.findall(prompt)) & (set(BASE_FILES) | set(BRANCHES) | {BASE_BRANCH})
        if named != _mentions(case):
            raise PilotError(f'{cid}: the prompt names {sorted(named)}, its facts {sorted(_mentions(case))}',
                             'pilot-facts')
        text, print_ = items.normalized_text(prompt), items.content_fingerprint(prompt)
        for kind, value in (('id', cid), ('text', text), ('fingerprint', print_),
                            ('facts', v2set._signature(case['facts']))):
            if value in seen[kind]:
                raise PilotError(f'{cid}: duplicate {kind} within the pilot', 'pilot-duplicate')
            seen[kind].add(value)
        if text in corpus.by_text:
            match = corpus.by_text[text]
            raise PilotError(f'{cid}: normalized text equals {match.family} {match.case_id}', 'leak-normalized-text')
        if print_ in corpus.by_fingerprint or items.id_fingerprint(cid) in corpus.id_sha256:
            raise PilotError(f'{cid}: fingerprint equals an earlier prompt set', 'leak-fingerprint')
        windows = items.window_hashes(prompt)
        shared = sorted(windows & corpus.window_sha256)
        if shared:
            match = corpus.by_window[shared[0]]
            raise PilotError(f'{cid}: shares a normalized 8-word window with {match.family} {match.case_id}',
                             'leak-window')
        for name, cue in corpus.cue_windows.items():
            if windows & cue:
                raise PilotError(f'{cid}: shares a normalized 8-word window with {name}', 'leak-window')
    return {'prompts': len(cases), 'classes': counts, 'executionAuthorization': False}


def check_references(cases: list[dict]) -> None:
    """Static Gate 0 on the pilot (no rollout): the reference request of every prompt scores valid under the unchanged
    SPEC-069 scorer through the real `analyze-work` service on the fixture workspace."""
    from scripts import spec078_gate0 as gate0
    analyzer = gate0.Analyzer()
    try:
        for case in cases:
            ok, why = analyzer.valid(case, *gate0.reference_request(case, str(analyzer.repository)))
            if not ok:
                raise PilotError(f'{case["id"]}: its reference request is not valid: {"; ".join(why)}',
                                 'pilot-reference-invalid')
    finally:
        analyzer.close()


# ----------------------------------------------------------------------------
# OD-21 (a): the variant arm, a laboratory build only
# ----------------------------------------------------------------------------
def _first_example(lines: list[str]) -> tuple[int, int]:
    """[start, stop) of the first fenced example (opening fence through closing fence and one blank line after it)."""
    start = next((i for i, line in enumerate(lines) if FIRST_EXAMPLE.match(line)), None)
    end = None if start is None else next((i for i in range(start + 1, len(lines)) if lines[i] == '```'), None)
    if end is None:
        raise PilotError('The analyze skill has no complete first example to remove', 'variant-undefined')
    stop = end + 1
    return start, stop + 1 if stop < len(lines) and lines[stop] == '' else stop


def remove_first_example(text: str) -> str:
    """The OD-21 variant of a skill text: its first fenced ```json kind=...``` example removed, nothing else."""
    lines = text.split('\n')
    start, stop = _first_example(lines)
    return '\n'.join(lines[:start] + lines[stop:])


def arms_record(skill_bytes: bytes) -> dict:
    """The OD-21 arm definitions and the digests the variant transform gives for ``skill_bytes`` (canonical)."""
    text = skill_bytes.decode('utf-8')
    lines = text.split('\n')
    start, stop = _first_example(lines)
    variant = remove_first_example(text)
    packaged, packaged_variant = package_skill(text), package_skill(variant)
    if remove_first_example(packaged) != packaged_variant:
        raise PilotError('The variant transform does not commute with the SPEC-054 packaging', 'variant-undefined')
    return {'schema': ARMS_SCHEMA, 'decision': 'OD-21 (a), T001 2026-11-29',
            'arms': [{'id': arm, 'build': ARM_BUILDS[arm]} for arm in ARM_IDS],
            'variant': {'transform': 'remove-first-example', 'canonicalSkill': SKILL, 'packagedSkill': PACKAGED,
                        'removedLines': [start + 1, stop],  # first and last removed line, 1-based
                        'removedSha256': sha256('\n'.join(lines[start:stop]).encode('utf-8'))},
            'digests': {'canonicalSha256': sha256(skill_bytes), 'variantCanonicalSha256': sha256(variant.encode()),
                        'packagedSha256': sha256(packaged.encode()),
                        'variantPackagedSha256': sha256(packaged_variant.encode())},
            'releasable': {SHIPPED: True, VARIANT: False, REPEAT: True}}


def _frozen_arms_sha256(root: Path) -> str | None:
    """The sha256 the pilot freeze records for ``arms.json``, or None when there is no such record."""
    try:
        entry = json.loads((root / PILOT_FREEZE).read_text('utf-8'))['pilot']['arms']
        return entry['sha256'] if entry['path'] == ARMS and isinstance(entry['sha256'], str) else None
    except (OSError, ValueError, KeyError, TypeError):
        return None


def check_arms(root: Path = ROOT) -> dict:
    """``arms.json`` is derived from an analyze skill at a digest the SPEC-079 freeze accepts, and it either equals
    the record of the canonical skill or is, byte for byte, the file the pilot freeze recorded.

    While the canonical skill is the one ``arms.json`` names, the record is rederived from it and compared, as
    before any freeze. Once the canonical skill has moved on (SPEC-079 amendment of 2026-12-24: a product edit no
    longer breaks the v4 freeze), the arms cannot be rederived from the checkout, so they stand only as the bytes
    ``prompts/pilot/FREEZE.json`` binds. Nothing here writes ``arms.json``; a new freeze still compares the result
    with ``arms_record`` of the skill at its plugin commit and refuses when they differ.
    """
    try:
        raw = (root / ARMS).read_bytes()
        recorded = json.loads(raw.decode('utf-8'))
        canonical = recorded['digests']['canonicalSha256']
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise PilotError(f'{ARMS} is not a readable arms record', 'arms-stale') from exc
    if canonical not in v4_mod.skill_digests(root):
        raise PilotError(f'{ARMS} is not derived from an analyze skill at a digest the SPEC-079 freeze accepts',
                         'skill-changed')
    skill = root / SKILL
    if skill.is_file() and sha256(skill.read_bytes()) == canonical:
        if recorded != arms_record(skill.read_bytes()):
            raise PilotError(f'{ARMS} does not match the canonical skill; rerun `arms --write` before the pilot '
                             'freeze', 'arms-stale')
        return recorded
    if _frozen_arms_sha256(root) != sha256(raw):
        raise PilotError(f'{ARMS} matches neither the canonical skill nor the pilot freeze', 'arms-stale')
    return recorded


def _base_arm(plugin_commit: str, model: str) -> levers.Arm:
    """The shipped arm as a SPEC-091 lever arm with no lever: `levers.verify_build` then checks a clean build of the
    commit with no overrides, no laboratory mark and every packaged skill at its recorded digest."""
    return levers.Arm(plugin_commit, 'claude-code', model, frozenset())


def build_variant(shipped: Path, dest: Path, digests: dict, *, plugin_commit: str, model: str) -> dict:
    """Copy a verified shipped build output to ``dest`` and give it the variant analyze skill (OD-21 (a)).

    The shipped build must pass `levers.verify_build` as the clean, unmarked build of ``plugin_commit`` and carry the
    packaged skill ``digests`` names. The copy is marked a non-releasable laboratory build that records the shipped
    inventory entries of the two files it rewrites, so `verify_variant` can rebuild the shipped build digest; its
    inventory is regenerated. Only the packaged skill, ``provenance.json`` and ``package-inventory.json`` differ."""
    shipped, dest = Path(shipped).resolve(), Path(dest).resolve()
    if any(path.is_relative_to(ROOT.resolve()) for path in (shipped, dest)) or dest.is_relative_to(shipped):
        raise PilotError('Variant builds live outside the repository and outside the shipped build',
                         'variant-in-repository')
    try:
        base = levers.verify_build(shipped, _base_arm(plugin_commit, model))
        original = (shipped / PACKAGED).read_bytes()
    except (levers.LeverError, OSError) as exc:
        raise PilotError(f'The shipped build is not the verified build of {plugin_commit}: {exc}',
                         'variant-base-invalid') from exc
    if sha256(original) != digests['packagedSha256']:
        raise PilotError('The shipped build does not carry the frozen analyze skill', 'variant-base-invalid')
    variant = remove_first_example(original.decode('utf-8')).encode('utf-8')
    if sha256(variant) != digests['variantPackagedSha256']:
        raise PilotError('The variant skill differs from its frozen digest', 'variant-digest-mismatch')
    if dest.exists():
        raise PilotError(f'{dest} already exists', 'variant-base-invalid')
    files = levers.inventory(shipped)
    provenance = json.loads((shipped / 'provenance.json').read_text('utf-8'))
    laboratory = {'schema': VARIANT_SCHEMA, 'arm': VARIANT, 'transform': 'remove-first-example', 'releasable': False,
                  'pluginCommit': plugin_commit, 'baseBuildDigest': base['buildDigest'],
                  'baseProvenanceSha256': _provenance_sha256(provenance),
                  'baseEntries': {path: files[path] for path in ('provenance.json', PACKAGED)},
                  'overlay': {'path': PACKAGED, 'originalSha256': sha256(original), 'variantSha256': sha256(variant)}}
    try:
        shutil.copytree(shipped, dest, symlinks=True)
        (dest / PACKAGED).write_bytes(variant)
        (dest / 'provenance.json').write_text(json.dumps(dict(provenance, laboratory=laboratory), sort_keys=True,
                                                         indent=2) + '\n', encoding='utf-8')
        package = json.loads((dest / 'package-inventory.json').read_text('utf-8'))
        (dest / 'package-inventory.json').write_text(json.dumps(dict(package, files=levers.inventory(dest)),
                                                                sort_keys=True, indent=2) + '\n', encoding='utf-8')
        record = verify_variant(dest, digests, plugin_commit=plugin_commit)
    except BaseException:
        shutil.rmtree(dest, ignore_errors=True)  # never leave a half-made variant to be measured or retried
        raise
    return dict(record, shippedBuildDigest=base['buildDigest'])


def _provenance_sha256(provenance: dict) -> str:
    return sha256(json.dumps(provenance, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode('utf-8'))


def verify_variant(plugin_dir: Path, digests: dict, *, plugin_commit: str) -> dict:
    """Refuse unless ``plugin_dir`` is exactly the variant `build_variant` makes: the laboratory mark, the frozen
    variant skill, and nothing else changed from the shipped build of ``plugin_commit`` (its digest rebuilt from the
    recorded base entries). A runner calls this before measuring the variant arm."""
    plugin = Path(plugin_dir)
    try:
        levers.verify_package(plugin)
        provenance = json.loads((plugin / 'provenance.json').read_text('utf-8'))
        lab = provenance['laboratory']
        skill = (plugin / PACKAGED).read_bytes()
        files = levers.inventory(plugin)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise PilotError('The variant build is not intact', 'variant-invalid') from exc
    if (not isinstance(lab, dict) or lab.get('schema') != VARIANT_SCHEMA or lab.get('releasable') is not False
            or lab.get('pluginCommit') != plugin_commit or provenance.get('sourceCommit') != plugin_commit
            or provenance.get('sourceDirty') is not False or (plugin / PACKAGED).is_symlink()
            or sha256(skill) != digests['variantPackagedSha256']
            or lab.get('overlay') != {'path': PACKAGED, 'originalSha256': digests['packagedSha256'],
                                      'variantSha256': digests['variantPackagedSha256']}
            or not isinstance(lab.get('baseEntries'), dict) or set(lab['baseEntries']) != {'provenance.json', PACKAGED}
            or lab.get('baseProvenanceSha256') != _provenance_sha256(
                {k: v for k, v in provenance.items() if k != 'laboratory'})
            or os.path.lexists(plugin / levers.SURFACE_OVERRIDES_NAME)):
        raise PilotError('The build is not the marked OD-21 variant of the frozen skill', 'variant-invalid')
    rebuilt = dict(files, **lab['baseEntries'])
    if levers._digest_of(rebuilt) != lab['baseBuildDigest']:
        raise PilotError('The variant differs from its shipped build outside the skill and provenance',
                         'variant-invalid')
    if not levers.release_problems(plugin):
        raise PilotError('The variant build would be releasable', 'variant-releasable')
    return {'baseBuildDigest': lab['baseBuildDigest'], 'buildDigest': levers._digest_of(files),
            'skillSha256': sha256(skill), 'shippedSkillSha256': digests['packagedSha256']}


# ----------------------------------------------------------------------------
# Estimates (REQ-032 / SC-037) and the sizing input
# ----------------------------------------------------------------------------
def majority(row: list[bool]) -> int:
    """Gate A pass: at least 2 of 3 repetitions valid (missing results already count as failed)."""
    return int(sum(row) >= 2)


def icc(rows: list[list[bool]]) -> float | None:
    """One-way ANOVA ICC(1) of per-prompt valid outcomes, k repetitions each; None when it is undefined."""
    n, k = len(rows), len(rows[0])
    means = [sum(r) / k for r in rows]
    grand = sum(means) / n
    msb = k * sum((m - grand) ** 2 for m in means) / (n - 1)
    msw = sum((x - m) ** 2 for r, m in zip(rows, means) for x in r) / (n * (k - 1))
    denominator = msb + (k - 1) * msw
    return None if denominator == 0 else (msb - msw) / denominator


def _variance(values: list[float]) -> float:
    mean = fmean(values)
    return sum((v - mean) ** 2 for v in values) / (len(values) - 1)


def _percentile(values: list[float], q: float) -> float:
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, max(0, math.ceil(q * len(ordered)) - 1))]


def _bootstrap(prompts: list[str], statistic, seed: int, alpha: float) -> list[float] | None:
    """Percentile interval of ``statistic`` over prompts resampled with replacement (seeded, recorded)."""
    rng = random.Random(seed)
    draws = []
    for _ in range(BOOTSTRAP_DRAWS):
        value = statistic([prompts[rng.randrange(len(prompts))] for _ in prompts])
        if value is not None:
            draws.append(value)
    if len(draws) < BOOTSTRAP_DRAWS // 2:
        return None
    return [_percentile(draws, alpha / 2), _percentile(draws, 1 - alpha / 2)]


def _proportion(x: int, n: int, alpha: float) -> dict:
    return {'value': x / n, 'count': x, 'of': n,
            'interval': [stats.clopper_pearson_lower(x, n, alpha / 2), stats.clopper_pearson_upper(x, n, alpha / 2)]}


def _outcomes(table, prompts: list[str], what: str) -> None:
    if not isinstance(table, dict) or set(table) != set(ARM_IDS) or any(
            not isinstance(table[arm], dict) or sorted(table[arm]) != prompts for arm in ARM_IDS) or any(
            not isinstance(table[a][p], list) or len(table[a][p]) != REPETITIONS
            or any(type(x) is not bool for x in table[a][p]) for a in ARM_IDS for p in prompts):
        raise PilotError(f'Every arm needs {REPETITIONS} boolean {what} outcomes on the same prompts',
                         'pilot-report-shape')


def estimate(valid: dict, invoked: dict, durations: list[float], *, authoring_seconds: float, alpha: float,
             seed: int, prompts: list[str] | None = None) -> dict:
    """SC-037 from per-prompt outcomes. ``valid[arm][prompt]`` is the list of three repetition outcomes (a missing
    result is False); ``invoked[arm][prompt]`` the same for "the rollout called the plugin's analyze-work"; durations
    the measured seconds of the scored rollouts; ``authoring_seconds`` the measured authoring and freezing time of all
    prompts. ``prompts`` names the frozen prompt ids the tables must cover exactly. Two-sided intervals at ``alpha``
    (OD-1); the discordance also gets its one-sided exact upper bound."""
    names = sorted((valid.get(SHIPPED) or {}) if isinstance(valid, dict) else {})
    if prompts is not None and sorted(prompts) != names:
        raise PilotError('The outcomes do not cover exactly the frozen pilot prompts', 'pilot-report-shape')
    prompts = names
    if len(prompts) < 2:
        raise PilotError('An estimate needs at least two prompts', 'pilot-report-shape')
    _outcomes(valid, prompts, 'valid')
    _outcomes(invoked, prompts, 'invocation')
    if not durations or authoring_seconds <= 0 or any(d <= 0 for d in durations):
        raise PilotError('The cost ratio needs measured authoring time and rollout durations', 'pilot-cost-missing')
    n = len(prompts)
    rate = {p: (sum(valid[VARIANT][p]) - sum(valid[SHIPPED][p])) / REPETITIONS for p in prompts}
    diff = {p: majority(valid[VARIANT][p]) - majority(valid[SHIPPED][p]) for p in prompts}
    discordant = sum(1 for p in prompts if diff[p])

    def rho_of(arm):
        return lambda sample: icc([valid[arm][p] for p in sample])

    rho = {arm: {'value': icc([valid[arm][p] for p in prompts]),
                 'interval': _bootstrap(prompts, rho_of(arm), seed, alpha)} for arm in ARM_IDS}
    rate_var = {'value': _variance(list(rate.values())),
                'interval': _bootstrap(prompts, lambda s: _variance([rate[p] for p in s]), seed + 1, alpha)}
    pass_var = {'value': _variance(list(diff.values())),
                'interval': _bootstrap(prompts, lambda s: _variance([diff[p] for p in s]), seed + 2, alpha)}
    discordance = dict(_proportion(discordant, n, alpha), upper=stats.clopper_pearson_upper(discordant, n, alpha),
                       advantage=sum(diff.values()) / n)
    first = {f'{p}|{r}': valid[SHIPPED][p][r] for p in prompts for r in range(REPETITIONS)}
    second = {f'{p}|{r}': valid[REPEAT][p][r] for p in prompts for r in range(REPETITIONS)}
    aa_pass = sum(1 for p in prompts if majority(valid[SHIPPED][p]) != majority(valid[REPEAT][p]))
    shipped_invoked = sum(invoked[SHIPPED][p][r] for p in prompts for r in range(REPETITIONS))
    clustered = _bootstrap(prompts, lambda s: sum(sum(invoked[SHIPPED][p]) for p in s) / (len(s) * REPETITIONS),
                           seed + 3, alpha)
    mean_rollout = fmean(durations)
    cost_ratio = (authoring_seconds / n) / mean_rollout
    out = {
        'prompts': n, 'repetitions': REPETITIONS, 'alpha': alpha, 'bootstrap': {'seed': seed, 'draws': BOOTSTRAP_DRAWS},
        'rho': {'value': rho[SHIPPED]['value'], 'interval': rho[SHIPPED]['interval'], 'arm': SHIPPED,
                'method': 'one-way ANOVA ICC(1) of per-prompt valid outcomes', 'perArm': rho},
        'validRateDifferenceVariance': dict(rate_var, arms=[VARIANT, SHIPPED], meanDifference=fmean(rate.values())),
        'majorityPassDifferenceVariance': dict(pass_var, arms=[VARIANT, SHIPPED]),
        'discordance': discordance,
        'aa': {'perRollout': runner.aa_drift(first, second, alpha),
               'majorityPassDiscordance': _proportion(aa_pass, n, alpha)},
        'invocationRate': dict(_proportion(shipped_invoked, n * REPETITIONS, alpha), arm=SHIPPED,
                               clusteredInterval=clustered,
                               signal='the rollout called analyze-work (a parsed attempt); a missing result counts as '
                                      'no call',
                               perArm={arm: sum(invoked[arm][p][r] for p in prompts for r in range(REPETITIONS))
                                       for arm in ARM_IDS}),
        'costRatio': {'value': cost_ratio, 'authoringSecondsPerPrompt': authoring_seconds / n,
                      'meanRolloutSeconds': mean_rollout, 'rollouts': len(durations)},
    }
    out['sizingInput'] = sizing_input(out)
    return out


def sizing_input(report: dict) -> dict:
    """The keyword values `lightning_selection.configure` and `lightning_stats` take from the pilot, plus the point
    estimates and intervals `lightning_runner.check_sizing_current` re-reads after a re-baseline (REQ-009, SC-058).

    A pilot that cannot size a slice (rho undefined or outside (0, 1), or an estimate without an interval holding it)
    gives a refused sizing input with its reason: no default size is substituted (plan.md item 15)."""
    rho, q, rate = report['rho'], report['discordance'], report['invocationRate']
    estimates = {'rho': rho['value'], 'discordance': q['value'], 'invocationRate': rate['value']}
    intervals = {'rho': rho['interval'], 'discordance': q['interval'], 'invocationRate': rate['interval']}
    base = {'schema': SIZING_SCHEMA, 'estimates': estimates, 'intervals': intervals}
    if rho['value'] is None or rho['value'] <= 0:
        return dict(base, refused='rho-undefined', reason=f'rho {rho["value"]!r} is not positive')
    if rho['value'] >= 1:  # every prompt 3/3 or 0/3: r* is 1 by the plan.md formula, but lightning_stats takes (0, 1)
        return dict(base, refused='rho-at-boundary', reason='rho is 1: the owner decides the elimination repetitions')
    for name, value in estimates.items():
        interval = intervals[name]
        if not (isinstance(interval, list) and len(interval) == 2 and interval[0] <= value <= interval[1]):
            return dict(base, refused='interval-missing', reason=f'{name} has no interval holding its estimate')
    return dict(base, refused=None, discordance=q['value'], discordance_upper=q['upper'], rho=rho['value'],
                cost_ratio=report['costRatio']['value'], shippedArmInvocationRate=rate['value'])


# ----------------------------------------------------------------------------
# CLI
# ----------------------------------------------------------------------------
def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest='command', required=True)
    sub.add_parser('check', help='check the pilot material (zero rollouts)')
    arms = sub.add_parser('arms', help='print the OD-21 digests of the current canonical skill')
    arms.add_argument('--write', action='store_true', help=f'write them to {ARMS}')
    args = parser.parse_args(argv)
    try:
        if args.command == 'arms':
            record = arms_record((ROOT / SKILL).read_bytes())
            if args.write:
                (ROOT / ARMS).write_text(dump(record), encoding='utf-8')
            print(dump(record), end='')
            return 0
        data = load_prompts()
        summary = check_prompts(data)
        check_references(data['cases'])
        summary['arms'] = check_arms()['digests']
        print(dump(summary), end='')
        return 0
    except PilotError as exc:
        print(f'{exc.code}: {exc}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
