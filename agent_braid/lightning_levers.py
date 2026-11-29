# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-091 T004: lever arms as laboratory builds (REQ-005, REQ-006, REQ-024, REQ-032, REQ-043).

A lever arm is a laboratory build of the plugin that differs from the shipped build only in lever flags. This module
applies the flags to a build output (the directory `scripts/build_native_plugin.py` wrote) and never to the
repository: the description overlay rewrites the packaged analyze skill of that build, and `alwaysLoad` and server
instructions go into the build's generic surface-overrides file, which the plugin facade serves without knowing where
it came from (ADR 0039: the MCP side never names this side, and this module imports no MCP module). The tool
definitions and the canonical skill stay byte-identical (REQ-023, REQ-043).

OD-10 (T001, 2026-11-29): ADR 0038 is amended before `_meta` or server instructions ship; laboratory builds may
measure first. `release_problems` and `surface_problems` are the release check: a lab build is never releasable, and a
shipped `_meta` or instruction change needs the accepted OD-10 amendment (REQ-024). OD-27 names the noise pilot's two
arms (`pilot_arms`). The hook and the explicit command are catalogued here and built by SPEC-091 T005.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import re
import stat


SCHEMA = 'braid-lightning-levers/v0.1'
LAB_SCHEMA = 'braid-lightning-lab-build/v0.1'

# REQ-005 lever catalogue, in this order. T004 builds the first three; T005 adds the hook and the explicit command.
LEVERS = ('alwaysLoad', 'serverInstructions', 'descriptionOverlay', 'hook', 'explicitCommand')
BUILDABLE = ('alwaysLoad', 'serverInstructions', 'descriptionOverlay')
# REQ-006: the only preregistered factorial whose cells may differ in more than one lever (REQ-013: description x hook).
FACTORIALS = {'description-x-hook': frozenset({'descriptionOverlay', 'hook'})}
LAB_HOSTS = frozenset({'claude-code'})  # REQ-025(b): no non-regression measurement exists for codex or opencode

# Host caps re-verified at T004 against the Claude Code documentation. The skill cap counts `description` plus
# `when_to_use`; server instructions and the description of a tool loaded upfront (as `alwaysLoad` makes it) share
# one cap, which was 2,048 characters before Claude Code v2.1.296, so lever texts are also held to that floor.
HOST_CAPS = {'claude-code': {
    'skillDescriptionChars': 1536, 'serverInstructionsChars': 4096, 'upfrontToolDescriptionChars': 4096,
    'legacyServerInstructionsChars': 2048, 'verified': '2026-11-29',
    'sources': ('https://code.claude.com/docs/en/skills', 'https://code.claude.com/docs/en/mcp',
                'https://code.claude.com/docs/en/settings-reference')}}

# Lever texts. Arm digests hash them, so an edit makes every arm that enables the lever a new arm.
ALWAYS_LOAD_META = {'anthropic/alwaysLoad': True}
LAB_INSTRUCTIONS_SENTENCE = ('analyze-work answers whether proposed tasks, branches or agent plans can run in parallel '
                             'or overlap: it reports their shared resources, dependencies, conflicts, conditions and '
                             'unknowns as an auditable evidence artifact.')
USE_CASE_FIRST_DESCRIPTION = ('Use when asked whether planned tasks, branches or agent work can run in parallel, '
                              'overlap, conflict or depend on each other; returns an auditable analysis of their '
                              'interactions, conditions and unknowns.')
OVERLAY_PATH = 'skills/analyze/SKILL.md'  # the packaged analyze skill inside a build output

# The shipped plugin server instructions (`INSTRUCTIONS` of the plugin facade); a change needs the OD-10 record.
SHIPPED_INSTRUCTIONS_SHA256 = 'db309ad73a14baa7d065d494dbdc243d2f09a7d13730881d40f0f7bb928715af'
SHIPPED_INSTRUCTIONS_CHARS = 232
# The facade's generic surface-overrides file (tests pin these to the facade's own constants).
SURFACE_OVERRIDES_NAME = 'surface-overrides.json'
SURFACE_OVERRIDES_SCHEMA = 'agent-braid-plugin-surface-overrides/v1'
ROOT = Path(__file__).resolve().parents[1]
ADR_0038 = ROOT / 'docs/adr/0038-analyze-work-request-contract.md'
# The OD-10 record is an accepted amendment line in ADR 0038, in the form its earlier amendment uses.
OD10_RECORD = re.compile(r'^- \*\*Amendment \(accepted \d{4}-\d{2}-\d{2}, SPEC-091 OD-10\):\*\*', re.M)
_MANIFEST_MAX_BYTES = 64 * 1024
_PROVENANCE_MAX_BYTES = 8 * 1024 * 1024
_COMMIT = re.compile(r'^[0-9a-f]{40}$')


class LeverError(ValueError):
    """A lever arm, comparison, build or lab manifest is refused."""


def _canonical(value) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode('utf-8')


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _lever_text(lever: str) -> str | None:
    """The text a buildable lever adds; read at call time so the digest follows the current constants."""
    return {'alwaysLoad': _canonical(ALWAYS_LOAD_META).decode(), 'serverInstructions': LAB_INSTRUCTIONS_SENTENCE,
            'descriptionOverlay': USE_CASE_FIRST_DESCRIPTION}.get(lever)


def _ordered(flags) -> list[str]:
    return [lever for lever in LEVERS if lever in flags]


@dataclass(frozen=True)
class Arm:
    """One arm: the pinned plugin commit, host and model, and the lever flags it enables (REQ-006)."""
    plugin_commit: str
    host: str
    model: str
    levers: frozenset

    def __post_init__(self):
        if not isinstance(self.plugin_commit, str) or not _COMMIT.match(self.plugin_commit):
            raise LeverError('pluginCommit must be a full 40-character commit')
        if not (isinstance(self.host, str) and self.host and isinstance(self.model, str) and self.model):
            raise LeverError('host and model must be named')
        if type(self.levers) is not frozenset or not self.levers <= set(LEVERS):
            raise LeverError(f'levers must be a frozenset of {", ".join(LEVERS)}')

    def record(self) -> dict:
        return {'pluginCommit': self.plugin_commit, 'host': self.host, 'model': self.model,
                'levers': _ordered(self.levers)}

    @property
    def digest(self) -> str:
        texts = {lever: _sha256(text.encode('utf-8')) for lever in self.levers
                 if (text := _lever_text(lever)) is not None}
        return 'sha256:' + _sha256(_canonical({'schema': SCHEMA, **self.record(), 'leverTexts': texts}))


def pilot_arms(plugin_commit: str, host: str, model: str) -> tuple[Arm, Arm]:
    """OD-27 (a): the gate B noise pilot compares the shipped build with the use-case-first description overlay."""
    return (Arm(plugin_commit, host, model, frozenset()),
            Arm(plugin_commit, host, model, frozenset({'descriptionOverlay'})))


def check_comparison(first: Arm, second: Arm, factorial: str | None = None) -> None:
    """REQ-006 / SC-007: compared arms share commit, host and model and differ in at most one lever.

    Inside a preregistered factorial (`FACTORIALS`) they may differ in any of that factorial's levers only.
    """
    if (first.plugin_commit, first.host, first.model) != (second.plugin_commit, second.host, second.model):
        raise LeverError('Compared arms must share the pinned plugin commit, host and model (REQ-006)')
    difference = first.levers ^ second.levers
    if factorial is None:
        if len(difference) > 1:
            raise LeverError(f'Compared arms differ in more than one lever outside a preregistered factorial '
                             f'(REQ-006): {", ".join(_ordered(difference))}')
        return
    if factorial not in FACTORIALS:
        raise LeverError(f'{factorial!r} is not a preregistered factorial')
    outside = difference - FACTORIALS[factorial]
    if outside:
        raise LeverError(f'Compared arms differ in levers outside the {factorial} factorial (REQ-006): '
                         f'{", ".join(_ordered(outside))}')


def cap_problems(host: str = 'claude-code') -> list[str]:
    """The host caps each lever text must fit (REQ-010 caps, re-verified at T004)."""
    caps = HOST_CAPS[host]
    problems = []
    if len(USE_CASE_FIRST_DESCRIPTION) > caps['skillDescriptionChars']:
        problems.append(f'The use-case-first skill description exceeds {caps["skillDescriptionChars"]} characters')
    limit = min(caps['serverInstructionsChars'], caps['legacyServerInstructionsChars'])
    if SHIPPED_INSTRUCTIONS_CHARS + 1 + len(LAB_INSTRUCTIONS_SENTENCE) > limit:
        problems.append(f'The lab server instructions exceed {limit} characters')
    return problems


def _replace_description(text: str) -> str:
    head, separator, rest = text.partition('\n---\n')
    lines = head.split('\n')
    found = [index for index, line in enumerate(lines) if line.startswith('description: ')]
    if not text.startswith('---\n') or not separator or len(found) != 1:
        raise LeverError('The packaged analyze skill has no single front-matter description')
    if any(line.startswith('when_to_use:') for line in lines):
        raise LeverError('The packaged analyze skill has when_to_use, which shares the description cap')
    lines[found[0]] = 'description: ' + USE_CASE_FIRST_DESCRIPTION
    return '\n'.join(lines) + separator + rest


def _write_atomic(path: Path, data: bytes) -> None:
    temporary = path.with_name(f'.{path.name}.lever-tmp')
    temporary.write_bytes(data)
    os.replace(temporary, path)


def _write_json(path: Path, value) -> None:
    _write_atomic(path, (json.dumps(value, sort_keys=True, indent=2) + '\n').encode('utf-8'))


def inventory(plugin: Path) -> dict:
    """The package inventory of a build (build-time only: imports the repository's build script)."""
    from scripts.build_native_plugin import inventory as package_inventory
    return package_inventory(plugin)


def verify_package(plugin: Path) -> None:
    from scripts.build_native_plugin import verify_package as verify
    verify(plugin)


def _digest_of(files: dict) -> str:
    return 'sha256:' + _sha256(_canonical(files))


def _build_digest(plugin: Path) -> str:
    return _digest_of(inventory(plugin))


def _skill_problems(plugin: Path, provenance: dict, overlay: dict | None) -> list[str]:
    """Every packaged skill matches the hash the build recorded; the analyze skill may carry only the recorded overlay."""
    skills = (provenance.get('skillNaming') or {}).get('skills') if isinstance(provenance.get('skillNaming'), dict) else None
    if not isinstance(skills, list) or not skills:
        return ['provenance.json records no packaged skill hashes']
    problems = []
    for skill in skills:
        try:
            path = f'skills/{skill["packagedName"]}/SKILL.md'
            actual = _sha256(_read_regular(plugin / path, _PROVENANCE_MAX_BYTES))
            recorded = skill['packagedSha256']
        except (LeverError, OSError, KeyError, TypeError):
            problems.append('a packaged skill is missing or unreadable')
            continue
        if path == OVERLAY_PATH and overlay is not None:
            if recorded != overlay.get('originalSha256') or actual != overlay.get('overlaySha256'):
                problems.append(f'{path} does not carry the recorded overlay')
        elif actual != recorded:
            problems.append(f'{path} differs from the packaged skill the build recorded')
    return problems


def expected_overrides(arm: Arm) -> dict | None:
    """The surface-overrides file `arm` puts in its build, or None when the arm changes neither `_meta` nor instructions."""
    if not arm.levers & {'alwaysLoad', 'serverInstructions'}:
        return None
    return {'schema': SURFACE_OVERRIDES_SCHEMA,
            'toolMeta': {'analyze-work': dict(ALWAYS_LOAD_META)} if 'alwaysLoad' in arm.levers else {},
            'instructionsSuffix': LAB_INSTRUCTIONS_SENTENCE if 'serverInstructions' in arm.levers else ''}


def _provenance(plugin: Path) -> dict:
    value = json.loads(_read_regular(plugin / 'provenance.json', _PROVENANCE_MAX_BYTES))
    if not isinstance(value, dict):
        raise LeverError('provenance.json is not an object')
    return value


def build_arm(plugin_dir, arm: Arm) -> dict:
    """Apply `arm`'s lever flags to a build output in place and return its build record.

    The build must be an intact, clean build of `arm.plugin_commit`. The shipped arm leaves every byte unchanged. Any
    lever first marks the provenance as a non-releasable laboratory build, then writes the surface overrides and the
    overlay and regenerates the package inventory, each file replaced atomically; a build interrupted part way stays
    marked and fails the release check.
    """
    plugin = Path(plugin_dir).resolve()
    if plugin.is_relative_to(ROOT):
        raise LeverError('Lever arms apply to a build output outside the repository only (REQ-043)')
    try:
        verify_package(plugin)
        provenance = _provenance(plugin)
    except LeverError:
        raise
    except (OSError, ValueError) as exc:
        raise LeverError('The build output is not intact; rebuild it before applying levers') from exc
    if 'laboratory' in provenance or os.path.lexists(plugin / SURFACE_OVERRIDES_NAME):
        raise LeverError('Lever flags were already applied to this build')
    problems = _skill_problems(plugin, provenance, None)
    if problems:
        raise LeverError('The build output is not intact: ' + '; '.join(problems))
    if provenance.get('sourceCommit') != arm.plugin_commit or provenance.get('sourceDirty') is not False:
        raise LeverError('The build is not a clean build of the arm plugin commit (REQ-006)')
    unbuildable = arm.levers - set(BUILDABLE)
    if unbuildable:
        raise LeverError(f'Not buildable before SPEC-091 T005: {", ".join(_ordered(unbuildable))}')
    if arm.levers and arm.host not in LAB_HOSTS:
        raise LeverError('Lever arms are built for claude-code only (REQ-025)')
    problems = cap_problems()
    if problems:
        raise LeverError('; '.join(problems))
    base = inventory(plugin)
    record = {'schema': LAB_SCHEMA, 'arm': arm.record(), 'armDigest': arm.digest, 'levers': _ordered(arm.levers),
              'baseBuildDigest': _digest_of(base)}
    if not arm.levers:
        return dict(record, buildDigest=record['baseBuildDigest'])
    overlaid = None
    if 'descriptionOverlay' in arm.levers:
        skill = plugin / OVERLAY_PATH
        if skill.is_symlink():
            raise LeverError('The packaged analyze skill is a link')
        original = skill.read_bytes()
        overlaid = _replace_description(original.decode('utf-8')).encode('utf-8')
        record['overlay'] = {'path': OVERLAY_PATH, 'originalSha256': _sha256(original),
                             'overlaySha256': _sha256(overlaid)}
    # The base entries of the files a lever build rewrites: with them verify_build rebuilds the base inventory and
    # checks that nothing else differs from the base build (REQ-006).
    touched = ['provenance.json', *([OVERLAY_PATH] if overlaid is not None else [])]
    laboratory = {'schema': LAB_SCHEMA, 'arm': arm.record(), 'armDigest': arm.digest, 'levers': record['levers'],
                  'releasable': False, 'base': {'buildDigest': record['baseBuildDigest'],
                                                'entries': {path: base[path] for path in touched}},
                  **({'overlay': record['overlay']} if overlaid is not None else {})}
    _write_json(plugin / 'provenance.json', dict(provenance, laboratory=laboratory))
    overrides = expected_overrides(arm)
    if overrides is not None:
        _write_json(plugin / SURFACE_OVERRIDES_NAME, overrides)
    if overlaid is not None:
        _write_atomic(plugin / OVERLAY_PATH, overlaid)
    package = json.loads((plugin / 'package-inventory.json').read_text(encoding='utf-8'))
    _write_json(plugin / 'package-inventory.json', dict(package, files=inventory(plugin)))
    return dict(record, buildDigest=_build_digest(plugin))


def _read_regular(path: Path, limit: int = _MANIFEST_MAX_BYTES) -> bytes:
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_size > limit:
        raise LeverError(f'{path.name} is not a regular file within its size limit')
    return path.read_bytes()


def verify_build(plugin_dir, arm: Arm) -> dict:
    """Refuse unless `plugin_dir` is exactly the build `build_arm` makes for `arm`; return its build record.

    A runner calls this before measuring an arm, so a damaged, mixed or mislabelled build never yields rollouts; the
    record's `baseBuildDigest` names the unmodified build, which every compared arm must share (`check_builds`).
    """
    plugin = Path(plugin_dir)
    try:
        verify_package(plugin)
        provenance = _provenance(plugin)
        if provenance.get('sourceCommit') != arm.plugin_commit or provenance.get('sourceDirty') is not False:
            raise LeverError('The build is not a clean build of the arm plugin commit')
        overrides_path = plugin / SURFACE_OVERRIDES_NAME
        overrides = (json.loads(_read_regular(overrides_path)) if os.path.lexists(overrides_path) else None)
        if overrides != expected_overrides(arm):
            raise LeverError('The surface overrides do not match the arm')
        files = inventory(plugin)
        record = {'schema': LAB_SCHEMA, 'arm': arm.record(), 'armDigest': arm.digest, 'levers': _ordered(arm.levers)}
        if not arm.levers:
            if 'laboratory' in provenance:
                raise LeverError('A laboratory build is not the shipped arm')
            problems = _skill_problems(plugin, provenance, None)
            if problems:
                raise LeverError('; '.join(problems))
            return dict(record, baseBuildDigest=_digest_of(files), buildDigest=_digest_of(files))
        laboratory = provenance.get('laboratory')
        if (not isinstance(laboratory, dict) or laboratory.get('schema') != LAB_SCHEMA
                or laboratory.get('arm') != arm.record() or laboratory.get('armDigest') != arm.digest
                or laboratory.get('releasable') is not False):
            raise LeverError('Build provenance does not mark this laboratory arm')
        overlay = laboratory.get('overlay')
        if ('descriptionOverlay' in arm.levers) != (overlay is not None):
            raise LeverError('Build provenance records an overlay the arm does not match')
        if overlay is not None:
            skill = _read_regular(plugin / OVERLAY_PATH, _PROVENANCE_MAX_BYTES)
            if (overlay.get('path') != OVERLAY_PATH
                    or 'description: ' + USE_CASE_FIRST_DESCRIPTION + '\n' not in skill.decode('utf-8')):
                raise LeverError('The packaged analyze skill does not carry the recorded overlay')
            record['overlay'] = overlay
        problems = _skill_problems(plugin, provenance, overlay)
        if problems:
            raise LeverError('; '.join(problems))
        base = laboratory['base']
        touched = ['provenance.json', *([OVERLAY_PATH] if overlay is not None else [])]
        if set(base['entries']) != set(touched):
            raise LeverError('Build provenance records unexpected base entries')
        rebuilt = {path: entry for path, entry in files.items() if path not in {*touched, SURFACE_OVERRIDES_NAME}}
        rebuilt.update(base['entries'])
        if _digest_of(rebuilt) != base['buildDigest']:
            raise LeverError('The build differs from its base build outside the lever files (REQ-006)')
    except LeverError:
        raise
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        raise LeverError('The build output is not intact') from exc
    return dict(record, baseBuildDigest=base['buildDigest'], buildDigest=_digest_of(files))


def check_builds(first: dict, second: dict, factorial: str | None = None) -> None:
    """REQ-006 on two `verify_build` records: one unmodified base build, and arms that differ only in lever flags."""
    if first.get('baseBuildDigest') != second.get('baseBuildDigest') or not first.get('baseBuildDigest'):
        raise LeverError('Compared arms must be lever builds of one base build (REQ-006)')
    arms = []
    for record in (first, second):
        stored = record['arm']
        arm = Arm(stored['pluginCommit'], stored['host'], stored['model'], frozenset(stored['levers']))
        if arm.digest != record.get('armDigest'):
            raise LeverError('A build record does not match its arm digest')
        arms.append(arm)
    check_comparison(*arms, factorial=factorial)


def od10_recorded(adr_text: str) -> bool:
    """True when ADR 0038 carries the accepted SPEC-091 OD-10 amendment (REQ-024)."""
    return OD10_RECORD.search(adr_text) is not None


def _od10(adr: Path) -> bool:
    try:
        return od10_recorded(Path(adr).read_text(encoding='utf-8'))
    except OSError:
        return False


def surface_problems(tools, instructions: str, adr: Path = ADR_0038) -> list[str]:
    """REQ-024: a shipped tool `_meta` or a changed server-instruction text needs the OD-10 record.

    `tools` and `instructions` are what the plugin facade serves; the caller lists them (this module imports no MCP
    module).
    """
    changes = []
    if _sha256(instructions.encode('utf-8')) != SHIPPED_INSTRUCTIONS_SHA256:
        changes.append('server instructions')
    changes += [f'{tool.name} _meta' for tool in tools if getattr(tool, 'meta', None)]
    if not changes or _od10(adr):
        return []
    return [f'{change} changed without the OD-10 amendment of ADR 0038 (REQ-024)' for change in changes]


def release_problems(plugin_dir, adr: Path = ADR_0038) -> list[str]:
    """SC-025: why a build output may not be released; empty for an untouched shipped build."""
    plugin = Path(plugin_dir)
    problems = []
    try:
        verify_package(plugin)
    except (OSError, ValueError):
        problems.append('package-inventory.json does not match the build bytes')
    try:
        provenance = _provenance(plugin)
    except (LeverError, OSError, ValueError):
        provenance = {}
        problems.append('provenance.json is unreadable')
    if 'laboratory' in provenance:
        problems.append('provenance.json marks a laboratory build, which is never releasable (REQ-025)')
    elif provenance:
        problems += _skill_problems(plugin, provenance, None)
    overrides_path = plugin / SURFACE_OVERRIDES_NAME
    if os.path.lexists(overrides_path):
        problems.append(f'{SURFACE_OVERRIDES_NAME} changes the served surface, which a release never carries '
                        '(REQ-025)')
        if not _od10(adr):
            problems.append(f'{SURFACE_OVERRIDES_NAME} changes `_meta` or server instructions without the OD-10 '
                            'amendment of ADR 0038 (REQ-024)')
    return problems
