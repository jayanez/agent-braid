# SPDX-License-Identifier: AGPL-3.0-only
"""A second source of the server or the skills of the native plugin, for `plugin doctor` (T10, point 6).

It reads the user configuration of one host and the names in its user skill directory. It never writes and runs
nothing. Of a configuration it keeps only the names of the servers that start Agent Braid: the rest, which can hold
an account or a token, is not kept or shown. Project files (`.mcp.json`, `.codex/config.toml`) are not read.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import shlex
import stat
import tomllib

from . import host_registry, plugin_legacy, plugin_opencode

_MAX_CONFIG_BYTES = 32 * 1024 * 1024  # Claude Code keeps its state in the same file


def _starts_agent_braid(entry) -> bool:
    """Whether a configured server starts Agent Braid: its module, its command, or the launcher of a package."""
    if not isinstance(entry, dict):
        return False
    command, arguments = entry.get('command'), entry.get('args', [])
    words = [*(command if isinstance(command, list) else [command]), *(arguments if isinstance(arguments, list) else [])]
    if not words or not all(isinstance(word, str) for word in words):
        return False
    return (any(word == 'agent_braid' or word.startswith('agent_braid.') for word in words)
            or Path(words[0]).name == 'agent-braid' or (Path(words[0]).name == 'launch' and words[1:3] == ['plugin', 'serve']))


def _names(servers) -> list[str]:
    return sorted(name for name, entry in servers.items() if _starts_agent_braid(entry)) if isinstance(servers, dict) else []


def _read(path: Path) -> bytes | None:
    """The bytes of a configuration, None when there is none; a ValueError or OSError when it cannot be used."""
    try:
        descriptor = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
    except FileNotFoundError:
        return None
    with os.fdopen(descriptor, 'rb') as stream:
        info = os.fstat(descriptor)
        if not stat.S_ISREG(info.st_mode) or info.st_size > _MAX_CONFIG_BYTES:
            raise ValueError('not a configuration file of a usable size')
        return stream.read(_MAX_CONFIG_BYTES)


def _claude_servers() -> list[tuple[str, str]]:
    configured = os.environ.get('CLAUDE_CONFIG_DIR')
    raw = _read((Path(configured) if configured else Path.home()) / '.claude.json')
    value = json.loads(raw) if raw is not None else {}
    if not isinstance(value, dict):
        raise ValueError('the configuration is not an object')
    found = [(name, shlex.join(['claude', 'mcp', 'remove', name, '--scope', 'user'])) for name in _names(value.get('mcpServers'))]
    projects = value.get('projects')
    for project, entry in sorted(projects.items()) if isinstance(projects, dict) else ():
        found += [(name, f"cd {shlex.quote(project)} && {shlex.join(['claude', 'mcp', 'remove', name, '--scope', 'local'])}")
                  for name in _names(entry.get('mcpServers') if isinstance(entry, dict) else None)]
    return found


def _codex_servers() -> list[tuple[str, str]]:
    raw = _read(Path(os.environ.get('CODEX_HOME') or Path.home() / '.codex') / 'config.toml')
    value = tomllib.loads(raw.decode()) if raw is not None else {}
    return [(name, shlex.join(['codex', 'mcp', 'remove', name])) for name in _names(value.get('mcp_servers'))]


def _opencode_servers(project: Path | None, plugin_root: Path) -> tuple[list[tuple[str, str]], bool]:
    """The servers of the files that can be read, and whether that is every file that exists."""
    found = []
    configurations, complete = plugin_opencode.configurations(project)
    for path, parsed in configurations:
        servers = parsed.get('mcp')
        found += [(name, f'remove the server {shlex.quote(name)} from "mcp" in {shlex.quote(str(path))}') for name in _names(servers)
                  if name != plugin_opencode.SERVER_NAME or plugin_opencode.server_differences(servers[name], plugin_root)]
    return found, complete


def _skill_directory(host: str) -> Path:
    if host == 'codex':
        return Path.home() / '.agents/skills'
    if host == 'opencode':
        return plugin_opencode.global_directory() / 'skills'
    configured = os.environ.get('CLAUDE_CONFIG_DIR')
    return (Path(configured) if configured else Path.home() / '.claude') / 'skills'


def find(host: str, plugin_root: Path, legacy, project: Path | None = None) -> tuple[list[tuple[str, str, str]], bool]:
    """(code, summary, next command) of each second source beside the plugin at `plugin_root`, and whether all was read.

    `legacy` makes the command that previews the removal of a standalone installation from its receipt.
    """
    host = host_registry.stored_input(host, 'plugin-assets')
    complete = True
    try:
        if host == 'opencode':
            servers, complete = _opencode_servers(project, plugin_root)
        else:
            servers = {'claude': _claude_servers, 'codex': _codex_servers}[host]()
    except (OSError, ValueError, RecursionError):
        servers, complete = [], False
    try:
        receipts = {item['serverName']: item['receipt'] for item in plugin_legacy.inventory(host)['receipts']
                    if item['status'] == 'owned-selection'}
    except (OSError, ValueError):
        receipts, complete = {}, False
    found = []
    for name, command in servers:
        if name in receipts:
            command = legacy(receipts[name])
        found.append(('duplicate-server', f'The host also starts Agent Braid as the server {name!r} of its own configuration, beside '
                      'the one of this plugin: the model sees the tools twice, and that one has its own consents. Keep one', command))
    names = [plugin_opencode.LEGACY_PREFIX + name for name in plugin_opencode.SKILL_IDS]
    skills = [path for path in (_skill_directory(host) / name for name in names) if (path / 'SKILL.md').is_file()]
    if skills:
        owned = next(iter(receipts.values()), None)
        found.append(('duplicate-skills', f'{len(skills)} skills of a standalone installation are in {skills[0].parent}, beside those '
                      'of this plugin. ' + ('Preview their removal from the receipt of that installation' if owned else
                                            'No receipt says who put them there: look at them, and remove them yourself'),
                      legacy(owned) if owned else shlex.join(['ls', '-ld', *map(str, skills)])))
    return found, complete
