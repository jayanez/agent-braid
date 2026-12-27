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
arms (`pilot_arms`).

T005 adds the last two arms. The hook arm copies a factual `UserPromptSubmit` hook into a claude-code laboratory build:
its context is the OD-4 text the owner approved on 2026-11-30, frozen by sha256 (`HOOK_TEXT_SHA256`, REQ-007), and the
hook reads the prompt only to discard it (REQ-008). OD-11 is deferred, so the hook exists in laboratory builds only and
a build carrying it is never releasable. The explicit command arm is the shipped build entered through the existing
`/agent-braid:analyze` skill (OD-12 (a)); it changes no byte, is checked as a deterministic entry
(`check_explicit_entry`, SC-006) and is never scored for recall. `hook_check` is the zero-quota availability check a
runner makes on a hook build before the T011 freeze (plan item 9).
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import sys


SCHEMA = 'braid-lightning-levers/v0.1'
LAB_SCHEMA = 'braid-lightning-lab-build/v0.1'

# REQ-005 lever catalogue, in this order. T004 built the first three; T005 the hook and the explicit command.
LEVERS = ('alwaysLoad', 'serverInstructions', 'descriptionOverlay', 'hook', 'explicitCommand')
# Levers that change build bytes. The explicit command arm is the shipped build entered through a command.
BUILDABLE = ('alwaysLoad', 'serverInstructions', 'descriptionOverlay', 'hook')
# REQ-006: the only preregistered factorial whose cells may differ in more than one lever (REQ-013: description x hook).
FACTORIALS = {'description-x-hook': frozenset({'descriptionOverlay', 'hook'})}
LAB_HOSTS = frozenset({'claude-code'})  # REQ-025(b): no non-regression measurement exists for codex or opencode

# Host caps re-verified at T004 against the Claude Code documentation. The skill cap counts `description` plus
# `when_to_use`; server instructions and the description of a tool loaded upfront (as `alwaysLoad` makes it) share
# one cap, which was 2,048 characters before Claude Code v2.1.296, so lever texts are also held to that floor.
HOST_CAPS = {'claude-code': {
    'skillDescriptionChars': 1536, 'serverInstructionsChars': 4096, 'upfrontToolDescriptionChars': 4096,
    'legacyServerInstructionsChars': 2048, 'verified': '2026-11-29',
    # T005, verified 2026-11-30: hook context over 10,000 characters is moved to a file and only previewed.
    'hookContextChars': 10000, 'hookVerified': '2026-11-30',
    'sources': ('https://code.claude.com/docs/en/skills', 'https://code.claude.com/docs/en/mcp',
                'https://code.claude.com/docs/en/settings-reference', 'https://code.claude.com/docs/en/hooks')}}

# Lever texts. Arm digests hash them, so an edit makes every arm that enables the lever a new arm.
ALWAYS_LOAD_META = {'anthropic/alwaysLoad': True}
LAB_INSTRUCTIONS_SENTENCE = ('analyze-work answers whether proposed tasks, branches or agent plans can run in parallel '
                             'or overlap: it reports their shared resources, dependencies, conflicts, conditions and '
                             'unknowns as an auditable evidence artifact.')
USE_CASE_FIRST_DESCRIPTION = ('Use when asked whether planned tasks, branches or agent work can run in parallel, '
                              'overlap, conflict or depend on each other; returns an auditable analysis of their '
                              'interactions, conditions and unknowns.')
OVERLAY_PATH = 'skills/analyze/SKILL.md'  # the packaged analyze skill inside a build output

# OD-4 (owner, 2026-11-30, option (b)): sha256 of the hook context text, UTF-8, without the file's final newline.
HOOK_TEXT_SHA256 = '3c5c4b03ff477b9512d993c50214ec41ba3e9a2d29f060f9c71fa3f10ae7f047'
# The hook script is frozen too: it is what keeps the prompt unread (REQ-008), and the arm digest covers it.
HOOK_SCRIPT_SHA256 = '847cb66a837c6e2a46a9aa84a91d71a40e141483687f3a73a8d2c55ff46ba069'
HOOK_SOURCE = Path(__file__).resolve().parents[1] / 'integrations/agent-braid/plugin/lab-hook'
HOOK_CONTEXT_NAME = 'context.txt'
HOOK_SCRIPT_NAME = 'user-prompt-submit.sh'
HOOK_DIR = 'hooks'  # Claude Code loads `hooks/hooks.json` from a plugin root
HOOK_FILES = (f'{HOOK_DIR}/hooks.json', f'{HOOK_DIR}/{HOOK_SCRIPT_NAME}', f'{HOOK_DIR}/{HOOK_CONTEXT_NAME}')
HOOK_CONFIG = {'hooks': {'UserPromptSubmit': [{'hooks': [
    {'type': 'command', 'command': f'sh "${{CLAUDE_PLUGIN_ROOT}}/{HOOK_DIR}/{HOOK_SCRIPT_NAME}"'}]}]}}
HOOK_CHECK_SCHEMA = 'braid-lightning-hook-check/v0.1'

# OD-12 (a): the explicit entry is the existing plugin skill; its check prompts are fixed here, each run 3 times.
EXPLICIT_COMMAND = '/agent-braid:analyze'
EXPLICIT_CHECK_PROMPTS = (
    'Task A renames the loader in config/load.py; task B adds a field to the schema in config/schema.py. '
    'Can they run at the same time?',
    'Two branches both edit docs/index.md and one of them also deletes docs/old.md. Do they conflict?',
    'Plan: first migrate the database table, then update the API handler that reads it. Is there a dependency?',
)
EXPLICIT_CHECK_REPETITIONS = 3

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
    """The text a lever adds; read at call time so the digest follows the current constants and hook source."""
    if lever == 'hook':
        return _canonical({'text': hook_text(), 'files': {path: _sha256(data)
                                                          for path, data in expected_hook_files().items()}}).decode()
    if lever == 'explicitCommand':
        return EXPLICIT_COMMAND
    return {'alwaysLoad': _canonical(ALWAYS_LOAD_META).decode(), 'serverInstructions': LAB_INSTRUCTIONS_SENTENCE,
            'descriptionOverlay': USE_CASE_FIRST_DESCRIPTION}.get(lever)


def _hook_source(name: str) -> bytes:
    return _read_regular(HOOK_SOURCE / name)


def hook_text() -> str:
    """The OD-4 hook context, refused unless it matches the frozen sha256 (REQ-007 / SC-008)."""
    try:
        data = _hook_source(HOOK_CONTEXT_NAME)
        text = data.decode('utf-8')
    except (OSError, UnicodeDecodeError) as exc:
        raise LeverError('The hook context file is missing or unreadable') from exc
    if not text.endswith('\n') or '\n' in text[:-1] or '\r' in text:
        raise LeverError('The hook context file must hold one line ending in a newline')
    if _sha256(text[:-1].encode('utf-8')) != HOOK_TEXT_SHA256:
        raise LeverError('The hook text differs from the frozen OD-4 hash (REQ-007)')
    return text[:-1]


def expected_hook_files() -> dict[str, bytes]:
    """The bytes a hook build adds, by path relative to the plugin root."""
    hook_text()
    script = _hook_source(HOOK_SCRIPT_NAME)
    if _sha256(script) != HOOK_SCRIPT_SHA256:
        raise LeverError('The hook script differs from its frozen hash (REQ-008)')
    return {f'{HOOK_DIR}/hooks.json': (json.dumps(HOOK_CONFIG, sort_keys=True, indent=2) + '\n').encode('utf-8'),
            f'{HOOK_DIR}/{HOOK_SCRIPT_NAME}': script,
            f'{HOOK_DIR}/{HOOK_CONTEXT_NAME}': _hook_source(HOOK_CONTEXT_NAME)}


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

    Inside a preregistered factorial (`FACTORIALS`) they may differ in any of that factorial's levers only. The explicit
    command arm is never compared for recall (REQ-005): it is checked as a deterministic entry instead.
    """
    if 'explicitCommand' in first.levers | second.levers:
        raise LeverError('The explicit command arm is checked as a deterministic entry and never scored for recall '
                         '(REQ-005)')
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


def hook_cap_problems(host: str = 'claude-code') -> list[str]:
    """The host cap on hook context (T005); reads the frozen hook text, so it raises if that text was changed."""
    limit = HOST_CAPS[host]['hookContextChars']
    return [f'The hook context exceeds {limit} characters'] if len(hook_text()) > limit else []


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


# Which files of a native build serve which host (scripts/build_native_plugin.py `assemble`). Claude Code loads
# `.claude-plugin/plugin.json` and `.mcp.json` (with `launch`, `runtime/` and `skills/`). Codex loads the
# agent-plugins `mcp.json`, the `com.openai` extension of `plugin.json` and the marketplace `.agents/plugins/
# marketplace.json`; OpenCode loads `package.json` and `opencode/index.js`. `plugin.json` itself stays: the MCP server
# reads its `version` (`plugin_mcp._plugin_version`), which every rollout records (SPEC-090 REQ-014).
CLAUDE_ENTRIES = ('.claude-plugin/plugin.json', '.mcp.json')
CODEX_FILES = ('mcp.json',)
CODEX_EXTENSION = 'com.openai'
CODEX_MARKETPLACE = '.agents'  # at the marketplace root, two levels above the plugin directory
OPENCODE_FILES = ('package.json', 'opencode')
CLAUDE_ONLY_SCHEMA = 'braid-lightning-claude-only/v0.1'


def _marketplace_root(plugin: Path) -> Path | None:
    return plugin.parents[1] if len(plugin.parents) > 1 and plugin.parent.name == 'plugins' else None


def packaged_hosts(plugin_dir) -> list[str]:
    """The hosts a build output carries an entry for, read from its files (not from its provenance)."""
    plugin = Path(plugin_dir)
    hosts = []
    if all((plugin / name).is_file() for name in CLAUDE_ENTRIES):
        hosts.append('claude')
    market = _marketplace_root(plugin)
    codex = any(os.path.lexists(plugin / name) for name in CODEX_FILES) \
        or (market is not None and os.path.lexists(market / CODEX_MARKETPLACE))
    try:
        manifest = json.loads((plugin / 'plugin.json').read_text('utf-8')) if (plugin / 'plugin.json').is_file() else {}
    except ValueError:
        manifest = {}
    if isinstance(manifest, dict) and CODEX_EXTENSION in (manifest.get('extensions') or {}):
        codex = True
    if codex:
        hosts.append('codex')
    if any(os.path.lexists(plugin / name) for name in OPENCODE_FILES):
        hosts.append('opencode')
    return hosts


def claude_only_package(plugin_dir) -> dict:
    """Strip a fresh, unlevered build output to its Claude Code entries (REQ-025): remove the Codex `mcp.json`, the
    `com.openai` extension of `plugin.json`, the marketplace `.agents/` directory and any OpenCode entry; then record
    in provenance the hosts the package now carries, read from its files, and regenerate the package inventory. The
    result is a laboratory package, never releasable (`release_problems`)."""
    plugin = Path(plugin_dir).resolve()
    if plugin.is_relative_to(ROOT):
        raise LeverError('A Claude Code-only package is made from a build output outside the repository only')
    try:
        verify_package(plugin)
        provenance = _provenance(plugin)
    except (OSError, ValueError) as exc:
        raise LeverError('The build output is not intact; rebuild it before packaging it for Claude Code') from exc
    if 'laboratory' in provenance or 'claudeOnly' in provenance:
        raise LeverError('The build output was already changed')
    removed = []
    for name in (*CODEX_FILES, *OPENCODE_FILES):
        path = plugin / name
        if path.is_dir() and not path.is_symlink():
            shutil.rmtree(path)
        elif os.path.lexists(path):
            path.unlink()
        else:
            continue
        removed.append(name)
    market = _marketplace_root(plugin)
    if market is not None and os.path.lexists(market / CODEX_MARKETPLACE):
        claude_market = market / '.claude-plugin' / 'marketplace.json'
        if not claude_market.is_file() or claude_market.is_symlink():
            raise LeverError(f'{market} is not an assembled build output; its {CODEX_MARKETPLACE} is left in place')
        if (market / CODEX_MARKETPLACE).is_symlink() or not (market / CODEX_MARKETPLACE).is_dir():
            raise LeverError(f'{market / CODEX_MARKETPLACE} is not a plain directory of the build output')
        shutil.rmtree(market / CODEX_MARKETPLACE)
        removed.append(f'../../{CODEX_MARKETPLACE}')
    manifest_path = plugin / 'plugin.json'
    if manifest_path.is_file():
        manifest = json.loads(manifest_path.read_text('utf-8'))
        extensions = dict(manifest.get('extensions') or {})
        if extensions.pop(CODEX_EXTENSION, None) is not None:
            manifest = {k: v for k, v in manifest.items() if k != 'extensions'}
            if extensions:
                manifest['extensions'] = extensions
            _write_json(manifest_path, manifest)
            removed.append(f'plugin.json#extensions.{CODEX_EXTENSION}')
    hosts = packaged_hosts(plugin)
    if hosts != ['claude']:
        raise LeverError(f'The Claude Code-only package carries the hosts {hosts}, not claude alone')
    record = {'schema': CLAUDE_ONLY_SCHEMA, 'removed': removed, 'releasable': False}
    _write_json(plugin / 'provenance.json', dict(provenance, hosts=hosts, claudeOnly=record))
    package = json.loads((plugin / 'package-inventory.json').read_text(encoding='utf-8'))
    _write_json(plugin / 'package-inventory.json', dict(package, files=inventory(plugin)))
    verify_package(plugin)
    return dict(record, hosts=hosts)


def hook_host_problems(plugin: Path, provenance: dict) -> list[str]:
    """REQ-025, positively: a hook build is packaged for Claude Code alone, by its provenance and by its files."""
    problems = []
    if provenance.get('hosts') != ['claude']:
        problems.append(f'A hook build must record hosts [\'claude\'] in its provenance, not '
                        f'{provenance.get("hosts")!r} (REQ-025)')
    found = packaged_hosts(plugin)
    if found != ['claude']:
        problems.append(f'A hook build must carry Claude Code entries only, not {found} (REQ-025)')
    return problems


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
    if ('laboratory' in provenance or os.path.lexists(plugin / SURFACE_OVERRIDES_NAME)
            or os.path.lexists(plugin / HOOK_DIR)):
        raise LeverError('Lever flags were already applied to this build')
    problems = _skill_problems(plugin, provenance, None)
    if problems:
        raise LeverError('The build output is not intact: ' + '; '.join(problems))
    if provenance.get('sourceCommit') != arm.plugin_commit or provenance.get('sourceDirty') is not False:
        raise LeverError('The build is not a clean build of the arm plugin commit (REQ-006)')
    if 'explicitCommand' in arm.levers and arm.levers != {'explicitCommand'}:
        raise LeverError('The explicit command arm is the shipped build entered through the command; it takes no '
                         'other lever (OD-12)')
    if arm.levers and arm.host not in LAB_HOSTS:
        raise LeverError('Lever arms are built for claude-code only (REQ-025)')
    problems = cap_problems()
    hook_files = None
    if 'hook' in arm.levers:
        host_problems = hook_host_problems(plugin, provenance)
        if host_problems:
            raise LeverError('; '.join(host_problems))
        problems += hook_cap_problems()
        hook_files = expected_hook_files()  # refuses a hook text that differs from the frozen hash (SC-008)
    if 'explicitCommand' in arm.levers:
        problems += explicit_command_problems(plugin)
    if problems:
        raise LeverError('; '.join(problems))
    base = inventory(plugin)
    record = {'schema': LAB_SCHEMA, 'arm': arm.record(), 'armDigest': arm.digest, 'levers': _ordered(arm.levers),
              'baseBuildDigest': _digest_of(base)}
    if not arm.levers & set(BUILDABLE):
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
    if hook_files is not None:
        (plugin / HOOK_DIR).mkdir()
        for path, data in hook_files.items():
            _write_atomic(plugin / path, data)
        record['hook'] = {'textSha256': HOOK_TEXT_SHA256,
                          'files': {path: _sha256(data) for path, data in hook_files.items()}}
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
        hook_paths = {path for path in files if path == HOOK_DIR or path.startswith(HOOK_DIR + '/')}
        if 'hook' in arm.levers:
            expected = expected_hook_files()
            if hook_paths != set(expected) or any(_read_regular(plugin / path) != data
                                                   for path, data in expected.items()):
                raise LeverError('The hook files do not match the frozen hook arm (REQ-007)')
            record['hook'] = {'textSha256': HOOK_TEXT_SHA256,
                              'files': {path: _sha256(data) for path, data in expected.items()}}
        elif hook_paths or os.path.lexists(plugin / HOOK_DIR):
            raise LeverError('The build carries a hook the arm does not enable')
        if 'explicitCommand' in arm.levers:
            problems = explicit_command_problems(plugin)
            if problems:
                raise LeverError('; '.join(problems))
        if not arm.levers & set(BUILDABLE):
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
        rebuilt = {path: entry for path, entry in files.items()
                   if path not in {*touched, SURFACE_OVERRIDES_NAME} and path not in hook_paths}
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
    elif 'claudeOnly' in provenance:
        problems.append('provenance.json marks a Claude Code-only laboratory package, which is never releasable '
                        '(REQ-025)')
    elif provenance:
        problems += _skill_problems(plugin, provenance, None)
    overrides_path = plugin / SURFACE_OVERRIDES_NAME
    if os.path.lexists(overrides_path):
        problems.append(f'{SURFACE_OVERRIDES_NAME} changes the served surface, which a release never carries '
                        '(REQ-025)')
        if not _od10(adr):
            problems.append(f'{SURFACE_OVERRIDES_NAME} changes `_meta` or server instructions without the OD-10 '
                            'amendment of ADR 0038 (REQ-024)')
    if os.path.lexists(plugin / HOOK_DIR):
        problems.append('The build carries a hook, which stays laboratory-only while OD-11 is open (REQ-025)')
    return problems


def explicit_command_problems(plugin_dir) -> list[str]:
    """OD-12 (a): the build carries the packaged `analyze` skill that `/agent-braid:analyze` names, and it reaches
    `analyze-work`; empty when the explicit entry exists."""
    try:
        text = _read_regular(Path(plugin_dir) / OVERLAY_PATH, _PROVENANCE_MAX_BYTES).decode('utf-8')
    except (LeverError, OSError, UnicodeDecodeError):
        return [f'The build has no readable {OVERLAY_PATH}, which {EXPLICIT_COMMAND} names (OD-12)']
    head, separator, body = text.partition('\n---\n')
    problems = []
    if not text.startswith('---\n') or not separator or 'name: analyze' not in head.split('\n'):
        problems.append(f'{OVERLAY_PATH} is not the skill named analyze that {EXPLICIT_COMMAND} invokes (OD-12)')
    if 'analyze-work' not in body:
        problems.append(f'{OVERLAY_PATH} does not direct the session to analyze-work (OD-12)')
    return problems


def explicit_command_prompt(prompt: str) -> str:
    """The prompt the explicit command arm submits: the documented command followed by the request."""
    if not isinstance(prompt, str) or not prompt.strip():
        raise LeverError('The explicit command needs a request')
    return f'{EXPLICIT_COMMAND} {prompt}'


def check_explicit_entry(rollouts, build_digest: str) -> dict:
    """REQ-005 / SC-006: every rollout of the explicit command arm on its check prompts reaches `analyze-work`.

    `rollouts` lists `{'prompt': <check prompt>, 'submitted': <explicit_command_prompt(prompt)>, 'buildDigest': ...,
    'calledAnalyzeWork': bool}`, one per rollout, all on the build `build_digest` names (the `verify_build` record of
    the explicit command arm). Each check prompt must have `EXPLICIT_CHECK_REPETITIONS` rollouts. The result is an
    entry check, not a recall estimate.
    """
    if not isinstance(rollouts, list):
        raise LeverError('The explicit command rollouts must be a list')
    if not isinstance(build_digest, str) or not re.fullmatch(r'sha256:[0-9a-f]{64}', build_digest):
        raise LeverError('The explicit command check needs the digest of the build it ran on')
    counts = dict.fromkeys(EXPLICIT_CHECK_PROMPTS, 0)
    problems = []
    for index, rollout in enumerate(rollouts):
        if not isinstance(rollout, dict) or set(rollout) != {'prompt', 'submitted', 'buildDigest', 'calledAnalyzeWork'}:
            problems.append(f'rollout {index} is not a check record')
            continue
        if rollout['prompt'] not in counts:
            problems.append(f'rollout {index} is not on a check prompt')
            continue
        counts[rollout['prompt']] += 1
        if rollout['submitted'] != explicit_command_prompt(rollout['prompt']):
            problems.append(f'rollout {index} was not submitted through {EXPLICIT_COMMAND}')
        if rollout['buildDigest'] != build_digest:
            problems.append(f'rollout {index} ran on another build')
        if rollout['calledAnalyzeWork'] is not True:
            problems.append(f'rollout {index} did not reach analyze-work')
    problems += [f'check prompt {number} has {count} of {EXPLICIT_CHECK_REPETITIONS} rollouts'
                 for number, count in enumerate(counts.values(), 1) if count != EXPLICIT_CHECK_REPETITIONS]
    if problems:
        raise LeverError('The explicit command is not a deterministic entry (SC-006): ' + '; '.join(problems))
    return {'command': EXPLICIT_COMMAND, 'buildDigest': build_digest, 'rollouts': len(rollouts),
            'reachedAnalyzeWork': len(rollouts)}


def _claude_validate(plugin: Path, claude: str) -> dict:
    """`claude plugin validate --strict` on the build: the host's own check of the manifest and hooks file, with no
    model call. `--strict` because the host only warns on a malformed hooks entry, which it then ignores at runtime."""
    import subprocess
    try:
        version = subprocess.run([claude, '--version'], capture_output=True, text=True, timeout=60)
        result = subprocess.run([claude, 'plugin', 'validate', '--strict', '--json', str(plugin)], capture_output=True,
                                text=True, timeout=120)
    except (OSError, subprocess.SubprocessError) as exc:
        return {'ran': False, 'error': type(exc).__name__}
    return {'ran': True, 'hostVersion': version.stdout.strip(), 'exitCode': result.returncode,
            'outputSha256': _sha256(result.stdout.encode('utf-8'))}


def hook_check(plugin_dir, arm: Arm, claude: str | None = None) -> dict:
    """Zero-quota availability check of a hook build, made before the T011 freeze (plan item 9, REQ-046).

    It verifies the build is exactly `arm`'s hook build, then runs the hook command as Claude Code runs it, with a
    `UserPromptSubmit` event whose prompt holds a fresh marker, in a scratch home and working directory: the hook must
    exit 0, print exactly the frozen text and leave the marker in no output and no file (SC-009). With `claude`, the
    host also validates the plugin. `status` is `unavailable` when any of this fails, which records the hook arm
    unavailable under plan item 9; otherwise `not-shown-unavailable`. Whether the context reaches a live session is
    observed per rollout (REQ-039), not here: this check spends no rollout.
    """
    if 'hook' not in arm.levers:
        raise LeverError('The hook check needs an arm with the hook lever')
    plugin = Path(plugin_dir).resolve()
    record = {'schema': HOOK_CHECK_SCHEMA, 'arm': arm.record(), 'armDigest': arm.digest,
              'textSha256': HOOK_TEXT_SHA256, 'hostDocumentation': HOST_CAPS['claude-code']['sources'][-1],
              'hostDocumentationVerified': HOST_CAPS['claude-code']['hookVerified']}
    problems = []
    try:
        record['build'] = verify_build(plugin, arm)
    except LeverError as exc:
        problems.append(f'build: {exc}')
    if not problems:
        problems += _run_hook(plugin, hook_text())
    if claude is not None:
        record['hostValidate'] = _claude_validate(plugin, claude)
        if record['hostValidate'].get('exitCode') != 0:
            problems.append('the host refused the plugin or could not validate it')
    record['problems'] = problems
    record['status'] = 'unavailable' if problems else 'not-shown-unavailable'
    return record


def _snapshot(*roots: Path) -> dict:
    return {path: path.read_bytes() for root in roots for path in root.rglob('*') if path.is_file()}


def _plugin_state(plugin: Path) -> dict:
    from scripts.build_native_plugin import inventory as package_inventory  # build-time only, as `inventory`
    return package_inventory(plugin, allow_host_markers=True)


def _run_hook(plugin: Path, text: str) -> list[str]:
    """Run the hook command of `plugin` once as the host does and return why it fails REQ-007 or REQ-008.

    It sees the hook's output and files written under the plugin, the scratch home, temporary directory and working
    directory. It cannot see writes elsewhere, network sends or an encoded prompt; the frozen script hash
    (`HOOK_SCRIPT_SHA256`) is the guard against those.
    """
    import subprocess
    import tempfile
    command = HOOK_CONFIG['hooks']['UserPromptSubmit'][0]['hooks'][0]['command']
    marker = 'braid-marker-' + os.urandom(16).hex()
    with tempfile.TemporaryDirectory() as scratch:
        home, cwd = Path(scratch, 'home'), Path(scratch, 'cwd')
        home.mkdir()
        cwd.mkdir()
        event = {'session_id': 'hook-check', 'transcript_path': str(home / 'transcript.jsonl'), 'cwd': str(cwd),
                 'hook_event_name': 'UserPromptSubmit', 'prompt': f'Please keep {marker} private.'}
        env = {'PATH': os.defpath, 'HOME': str(home), 'TMPDIR': str(home), 'CLAUDE_PLUGIN_ROOT': str(plugin)}
        before = _plugin_state(plugin)
        try:
            result = subprocess.run(['/bin/sh', '-c', command], input=json.dumps(event), capture_output=True,
                                    text=True, cwd=cwd, env=env, timeout=30)
        except (OSError, subprocess.SubprocessError) as exc:
            return [f'the hook did not run: {type(exc).__name__}']
        after = _plugin_state(plugin)
        problems = []
        if result.returncode != 0:
            problems.append(f'the hook exited {result.returncode}')
        if result.stdout != text + '\n':
            problems.append('the hook printed something other than the frozen text (REQ-007)')
        if marker in result.stdout or marker in result.stderr:
            problems.append('the prompt appears in the hook output (REQ-008)')
        if after != before or any(marker.encode() in data for data in _snapshot(home, cwd).values()):
            problems.append('the hook wrote a file (REQ-008)')
    return problems


def main(argv=None) -> int:
    """`python -m agent_braid.lightning_levers hook-check BUILD --commit SHA --model MODEL [--claude PATH]`."""
    import argparse
    parser = argparse.ArgumentParser(prog='python -m agent_braid.lightning_levers')
    commands = parser.add_subparsers(dest='command', required=True)
    check = commands.add_parser('hook-check', help='zero-quota availability check of a hook laboratory build')
    check.add_argument('build', help='the plugin directory of a build that build_arm made for the hook arm')
    check.add_argument('--commit', required=True)
    check.add_argument('--model', required=True)
    check.add_argument('--levers', default='hook', help='comma-separated levers of the arm (must include hook)')
    check.add_argument('--claude', help='a claude executable; adds `claude plugin validate` (no model call)')
    args = parser.parse_args(argv)
    try:
        record = hook_check(args.build, Arm(args.commit, 'claude-code', args.model,
                                            frozenset(args.levers.split(','))), claude=args.claude)
    except LeverError as exc:
        print(f'refused: {exc}', file=sys.stderr)
        return 2
    print(json.dumps(record, sort_keys=True, indent=2))
    return 0 if record['status'] == 'not-shown-unavailable' else 1


if __name__ == '__main__':
    raise SystemExit(main())
