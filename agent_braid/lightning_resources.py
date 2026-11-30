# SPDX-License-Identifier: AGPL-3.0-only
# Candidate role adapted from microsoft/agent-lightning agentlightning/types/resources.py (PromptTemplate) at commit
# 6db3c73dc0af2e50fe80e56873a57c1703f1b2a7 (v0.x), Copyright (c) Microsoft Corporation, MIT License
# (LICENSES/Agent-Lightning-MIT.txt). Changes: Pydantic resource replaced by an exact-key, content-addressed
# record (sha256, parent, origin, algorithm lineage, contamination checks); the template text is stored beside
# the record, never inside it; no template engine. See docs/development/THIRD_PARTY.md.
"""Versioned prompt candidates for Braid Lightning optimization (SPEC-072 REQ-002) and their targets (SPEC-091 REQ-009).

A `skill` candidate is the whole body of the analyze skill below its fixed front matter (SPEC-072 P3). The record
carries digests, lineage and scores only; the text lives in `candidates/<sha256>.md` beside the run.

SPEC-091 OD-14 (T001, 2026-11-29) adds two target kinds: the skill front-matter `description` and the MCP server
instructions. `split_target` cuts a target out of its source and `recombine` puts a candidate back; every byte outside
the target stays unchanged and is hashed (`Split.rest`), and `check_size` refuses, without truncating, a candidate
above its host cap (REQ-010). OD-14 leaves the tool description out, so the ADR 0038 D12 cap binds no target here.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import re

from .lightning_levers import HOST_CAPS, SHIPPED_INSTRUCTIONS_CHARS, SHIPPED_INSTRUCTIONS_SHA256
from .lightning_schema import (LightningSchemaError, _RFC3339, _boolean, _choice, _digest, _exact, _identifier,
                               _integer, _number)

CANDIDATE_SCHEMA = 'braid-lightning-candidate/v0.1'
ORIGIN_PATH = 'integrations/agent-braid/skills/agent-braid-analyze/SKILL.md'
ALGORITHMS = ('baseline', 'apo', 'gepa')
MAX_TEXT = 64 * 1024
MAX_CALLS = 64
# Fields a later record for the same sha256 may change; every other field identifies the candidate.
EVALUATIVE = frozenset({'devScore', 'paretoMember', 'createdAt'})


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def split_skill(raw: str) -> tuple[str, str]:
    """Split a skill file into its front matter (with both fences) and the candidate body."""
    if not isinstance(raw, str) or not raw.startswith('---\n'):
        raise LightningSchemaError('Skill file lacks front matter', 'candidate-front-matter')
    end = raw.find('\n---\n', 4)
    if end < 0:
        raise LightningSchemaError('Skill front matter is not closed', 'candidate-front-matter')
    return raw[:end + 5], raw[end + 5:]


# SPEC-091 OD-14: the target kinds; `skill` is the SPEC-072 body and keeps its bytes (REQ-029).
TARGET_KINDS = ('skill', 'skill-description', 'server-instructions')
_DESCRIPTION_KEY = 'description: '
# A plain YAML scalar on one line: no indicator first, no `: ` or ` #` inside, no final `:`, no surrounding blanks,
# and nothing a YAML 1.1 or 1.2 resolver reads as a boolean, null, number or date.
_YAML_INDICATORS = tuple('-?:,[]{}#&*!|>\'"%@`')
_YAML_NON_STRING = re.compile(r'(?i:true|false|yes|no|on|off|y|n|null|~|[-+]?\.?(?:inf|nan)|[-+.]?[0-9][0-9a-z_.:+-]*)')


def _plain_line(text: str) -> bool:
    return (text == text.strip() and text.isprintable()  # isprintable also refuses line breaks and tabs
            and not text.startswith(_YAML_INDICATORS) and not text.endswith(':') and ': ' not in text
            and ' #' not in text and not _YAML_NON_STRING.fullmatch(text))


def _chars(text: str) -> int:
    """Characters as the host may count them: code points, or UTF-16 units when more (astral characters)."""
    return max(len(text), len(text.encode('utf-16-le')) // 2)


@dataclass(frozen=True)
class Split:
    """A target cut out of its source: `before + text + after` is the source, byte for byte."""
    kind: str
    before: str
    text: str
    after: str

    @property
    def rest(self) -> dict:
        """The digests of every byte outside the target (REQ-009); for `skill`, `beforeSha256` is the SPEC-072
        `frontMatterSha256` and `after` is empty."""
        return {'beforeSha256': sha256_text(self.before), 'afterSha256': sha256_text(self.after)}


def _kind(kind) -> str:
    if kind not in TARGET_KINDS:
        raise LightningSchemaError(f'Target kind must be one of {", ".join(TARGET_KINDS)}', 'target-kind')
    return kind


def split_target(kind: str, raw: str) -> Split:
    """Split `raw` into the `kind` target and the bytes around it.

    `skill` and `skill-description` read a skill file; `server-instructions` reads the instructions the plugin facade
    serves, which start with the shipped text (its digest is pinned) and a space before the target.
    """
    if _kind(kind) == 'server-instructions':
        if not isinstance(raw, str):
            raise LightningSchemaError('Server instructions must be text', 'target-source')
        shipped = raw[:SHIPPED_INSTRUCTIONS_CHARS]
        if sha256_text(shipped) != SHIPPED_INSTRUCTIONS_SHA256 or raw[SHIPPED_INSTRUCTIONS_CHARS:][:1] != ' ':
            raise LightningSchemaError('The server instructions do not start with the shipped text and a space',
                                       'target-source')
        cut = SHIPPED_INSTRUCTIONS_CHARS + 1
        return Split(kind, raw[:cut], raw[cut:], '')
    front, body = split_skill(raw)
    if kind == 'skill':
        return Split(kind, front, body, '')
    lines = front.split('\n')
    found = [index for index, line in enumerate(lines) if line.startswith(_DESCRIPTION_KEY)]
    if (len(found) != 1 or any(line.startswith('when_to_use:') for line in lines)
            or not _plain_line(lines[found[0]][len(_DESCRIPTION_KEY):])
            or lines[found[0] + 1].startswith((' ', '\t'))):  # a continuation line would join the description
        raise LightningSchemaError('The skill front matter needs one plain single-line description and no '
                                   'when_to_use', 'target-source')
    before = '\n'.join(lines[:found[0]] + [_DESCRIPTION_KEY])
    after = '\n' + '\n'.join(lines[found[0] + 1:]) + body
    return Split(kind, before, lines[found[0]][len(_DESCRIPTION_KEY):], after)


def check_size(kind: str, text: str, host: str = 'claude-code') -> str:
    """Return `text` if it fits the `kind` target and its host cap (REQ-010); refuse it otherwise, never truncate.

    The caps are those re-verified at SPEC-091 T004 (`lightning_levers.HOST_CAPS`): the skill cap counts the
    description (a `when_to_use` field is refused by `split_target`), and the served server instructions, shipped text
    included, are held to the lower of the current and the legacy cap, as the lever texts are. Characters count as
    code points or UTF-16 units, whichever is more, so an astral character never slips a candidate past the host.
    """
    if not isinstance(text, str) or not text.strip() or len(text.encode('utf-8')) > MAX_TEXT:
        raise LightningSchemaError('Candidate text must be non-empty and at most 64 KiB', 'candidate-text')
    if _kind(kind) == 'skill':
        return text
    caps = HOST_CAPS.get(host)
    if caps is None:
        raise LightningSchemaError(f'No verified caps for host {host}', 'target-host')
    if kind == 'skill-description':
        if not _plain_line(text):
            raise LightningSchemaError('A description candidate must be one plain YAML string line', 'candidate-form')
        limit, size = caps['skillDescriptionChars'], _chars(text)
    else:
        limit = min(caps['serverInstructionsChars'], caps['legacyServerInstructionsChars'])
        size = SHIPPED_INSTRUCTIONS_CHARS + 1 + _chars(text)
    if size > limit:
        raise LightningSchemaError(f'The {kind} candidate is {size} characters; the {host} cap is {limit}',
                                   'candidate-size')
    return text


def recombine(split: Split, text: str, host: str = 'claude-code') -> str:
    """The source with `text` in place of the target, after `check_size`; the bytes around it are `split`'s own."""
    return split.before + check_size(split.kind, text, host) + split.after


def check_text(text: str, sha256: str) -> str:
    """Return `text` if it is the candidate body named by `sha256`; refuse otherwise."""
    if not isinstance(text, str) or not text.strip() or len(text.encode('utf-8')) > MAX_TEXT:
        raise LightningSchemaError('Candidate text must be non-empty and at most 64 KiB', 'candidate-text')
    if sha256_text(text) != sha256:
        raise LightningSchemaError('Candidate text does not match its sha256', 'candidate-hash-mismatch')
    return text


def _score(value, where: str):
    if value is None:
        return None
    value = _exact(value, {'d4FirstAttempt', 'schemaValid', 'rollouts'}, where)
    _number(value['d4FirstAttempt'], f'{where}.d4FirstAttempt', low=0, high=1)
    _number(value['schemaValid'], f'{where}.schemaValid', low=0, high=1)
    _integer(value['rollouts'], f'{where}.rollouts', low=1, high=10_000)
    return value


@dataclass(frozen=True)
class Candidate:
    """One `braid-lightning-candidate/v0.1` record (SPEC-072 contracts/candidate.md)."""
    value: dict

    KEYS = frozenset({'schema', 'sha256', 'parentSha256', 'originPath', 'frontMatterSha256', 'algorithm', 'round',
                      'optimizerCalls', 'optimizerTemplateSha256', 'contaminationCheck', 'devScore', 'paretoMember',
                      'createdAt', 'promotion', 'executionAuthorization'})

    @classmethod
    def parse(cls, value) -> 'Candidate':
        value = _exact(value, set(cls.KEYS), 'candidate')
        if value['schema'] != CANDIDATE_SCHEMA:
            raise LightningSchemaError('Unknown candidate schema', 'record-schema')
        if value['promotion'] != 'none' or value['executionAuthorization'] is not False:
            raise LightningSchemaError('Candidates carry no promotion or execution authority', 'record-shape')
        _digest(value['sha256'], 'candidate.sha256')
        parent = _digest(value['parentSha256'], 'candidate.parentSha256', optional=True)
        if value['originPath'] != ORIGIN_PATH:
            raise LightningSchemaError('candidate.originPath must be the analyze skill', 'candidate-origin')
        _digest(value['frontMatterSha256'], 'candidate.frontMatterSha256')
        algorithm = _choice(value['algorithm'], ALGORITHMS, 'candidate.algorithm')
        round_ = _integer(value['round'], 'candidate.round', high=100)
        calls = value['optimizerCalls']
        if not isinstance(calls, list) or len(calls) > MAX_CALLS or len(set(calls)) != len(calls):
            raise LightningSchemaError('candidate.optimizerCalls must be a list of distinct call ids', 'record-shape')
        for index, call in enumerate(calls):
            _identifier(call, f'candidate.optimizerCalls[{index}]')
        template = _digest(value['optimizerTemplateSha256'], 'candidate.optimizerTemplateSha256', optional=True)
        checks = value['contaminationCheck']
        if not isinstance(checks, list) or len(checks) != len(calls):
            raise LightningSchemaError('candidate.contaminationCheck needs one entry per optimizer call', 'record-shape')
        for index, check in enumerate(checks):
            where = f'candidate.contaminationCheck[{index}]'
            check = _exact(check, {'inputSha256', 'passed'}, where)
            _digest(check['inputSha256'], f'{where}.inputSha256')
            if _boolean(check['passed'], f'{where}.passed') is not True:
                raise LightningSchemaError('A candidate cannot come from a refused optimizer call',
                                           'holdout-contamination')
        if parent is None and (round_ != 0 or calls or algorithm != 'baseline'):
            raise LightningSchemaError('Only the round-0 baseline seed has no parent', 'candidate-lineage')
        if parent is not None and (round_ == 0 or not calls or algorithm == 'baseline'):
            raise LightningSchemaError('An optimized candidate needs a parent, a round and optimizer calls',
                                       'candidate-lineage')
        if parent == value['sha256']:
            raise LightningSchemaError('A candidate cannot be its own parent', 'candidate-lineage')
        if (template is None) != (not calls):
            raise LightningSchemaError('optimizerTemplateSha256 is set exactly when optimizer calls exist',
                                       'candidate-lineage')
        score = value['devScore']
        if score is not None:
            score = _exact(score, {'minibatch', 'full'}, 'candidate.devScore')
            _score(score['minibatch'], 'candidate.devScore.minibatch')
            _score(score['full'], 'candidate.devScore.full')
        if _boolean(value['paretoMember'], 'candidate.paretoMember') and algorithm != 'gepa':
            raise LightningSchemaError('paretoMember is GEPA only', 'record-shape')
        if not isinstance(value['createdAt'], str) or not _RFC3339.fullmatch(value['createdAt']):
            raise LightningSchemaError('candidate.createdAt must be UTC RFC 3339', 'record-type')
        return cls(json.loads(json.dumps(value)))

    @property
    def sha256(self) -> str:
        return self.value['sha256']

    def to_dict(self) -> dict:
        return json.loads(json.dumps(self.value))


def seed(skill_raw: str, *, created_at: str, dev_score: dict | None = None) -> tuple[Candidate, str]:
    """The round-0 baseline candidate and its body from the analyze skill bytes (contracts/candidate.md)."""
    front, body = split_skill(skill_raw)
    record = Candidate.parse({
        'schema': CANDIDATE_SCHEMA, 'sha256': sha256_text(body), 'parentSha256': None, 'originPath': ORIGIN_PATH,
        'frontMatterSha256': sha256_text(front), 'algorithm': 'baseline', 'round': 0, 'optimizerCalls': [],
        'optimizerTemplateSha256': None, 'contaminationCheck': [], 'devScore': dev_score, 'paretoMember': False,
        'createdAt': created_at, 'promotion': 'none', 'executionAuthorization': False})
    return record, check_text(body, record.sha256)


def latest(records: list[Candidate]) -> dict[str, Candidate]:
    """Latest record per sha256; later records may change only devScore, paretoMember and createdAt."""
    found: dict[str, Candidate] = {}
    for record in records:
        previous = found.get(record.sha256)
        if previous is not None:
            identity = {k: v for k, v in previous.value.items() if k not in EVALUATIVE}
            if identity != {k: v for k, v in record.value.items() if k not in EVALUATIVE}:
                raise LightningSchemaError('A later candidate record changed identifying fields',
                                           'candidate-immutable')
        found[record.sha256] = record
    for record in found.values():
        parent = record.value['parentSha256']
        if parent is not None and parent not in found:
            raise LightningSchemaError('Candidate parent is not recorded in this run', 'candidate-lineage')
    return found
