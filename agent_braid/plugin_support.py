# SPDX-License-Identifier: AGPL-3.0-only
"""The report that a person can give to somebody who helps: `plugin doctor --support` (T10, point 5).

It is made from the full report of doctor and copies no text of it. Every value is a constant of this module, a
number, a boolean, or a version with a closed form. What has another form is `unrecognized`, or is counted as `other`, so a path,
a name or a message that reaches the full report cannot reach this one.
"""
from __future__ import annotations

from collections import Counter
import os
import platform
import re
import shutil
import subprocess

from . import __version__, host_registry, plugin_registry as registry
from .git_analysis_env import absolute_search_path

SCHEMA = 'agent-braid-plugin-support/v0.1'
_VERSION = re.compile(r'\d{1,5}(\.\d{1,5}){1,3}((-(alpha|beta|rc)\.|a|b|rc)\d{1,4})?')
_HOST_VERSION = re.compile(rb'(?:[a-z-]{1,20} )?v?(\d{1,5}(?:\.\d{1,5}){1,3})(?![\d.])')
STATUSES = ('configured', 'setup-required', 'migration-required', 'registry-unusable')
VERDICTS = ('ok', 'action-required', 'failed')
PROBLEMS = ('git-unavailable', 'git-version-unreadable', 'git-too-old', 'git-timeout', 'git-refuses', 'git-data-elsewhere',
            'registry-newer', 'registry-unusable', 'registry-prune', 'migration-required', 'state-not-private', 'results-missing',
            'workspace-unavailable', 'no-usable-workspace', 'setup-required', 'package-invalid', 'duplicate-plugin-source',
            'duplicate-server', 'duplicate-skills')
OPENCODE = ('collision', 'duplicate-guidance', 'duplicate-plugin-source', 'server-collision', 'ambiguous-configuration')
NOT_CHECKED = ('host-connection', 'package', 'standalone-installation')
_LISTS = {'usableWorkspaces': 'workspaces', 'unavailableWorkspaces': 'unavailableWorkspaces',
          'unsafeWorkspaces': 'unsafeWorkspaces', 'staleWorktreeRoots': 'staleWorktreeRoots'}


def _closed(value, allowed) -> str:
    return value if value in allowed else 'other'


def _version(value) -> str | None:
    if value is None:
        return None
    return value if isinstance(value, str) and _VERSION.fullmatch(value) else 'unrecognized'


def _leading(value) -> str | None:
    """The number at the start of a longer answer, such as that of `git --version`."""
    if value is None:
        return None
    number = re.match(r'\d{1,5}(\.\d{1,5}){1,3}(?![\d.])', value)
    return number[0] if number else 'unrecognized'


def _codes(items, allowed) -> dict:
    return dict(sorted(Counter(_closed(item['code'], allowed) for item in items).items()))


def host_version(host: str) -> str | None:
    """The number that `<host> --version` prints; None when the host is not found or does not answer. It starts no session."""
    command = host_registry.spelling(host, 'plugin-assets')  # that surface stores the name of the program
    path = shutil.which(command, path=absolute_search_path(os.environ.get('PATH')))
    if path is None:
        return None
    try:
        result = subprocess.run([path, '--version'], stdin=subprocess.DEVNULL, capture_output=True, timeout=10, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if result.returncode:
        return None
    number = _HOST_VERSION.match(result.stdout[:256].lower().strip())
    return number[1].decode() if number else 'unrecognized'


def report(full: dict, host: str | None, home, supported: bool) -> dict:
    """The report for support from the full one of doctor."""
    system, machine = platform.system(), platform.machine()
    libc, libc_version = platform.libc_ver()
    rows = full.get('workspaces', ())
    output = {
        'schema': SCHEMA,
        'verdict': _closed(full['verdict'], VERDICTS),
        'status': _closed(full['status'], STATUSES),
        'versions': {'package': _version(__version__), 'plugin': _version(full.get('pluginVersion')),
                     'python': _leading(platform.python_version()), 'git': _leading(full['gitVersion'])},
        'platform': {'system': _closed(system, ('Darwin', 'Linux', 'Windows')),
                     'machine': _closed(machine, ('arm64', 'aarch64', 'x86_64', 'AMD64')),
                     'macos': _version(platform.mac_ver()[0] or None), 'glibc': _version(libc_version) if libc == 'glibc' else None,
                     'supported': supported},
        'host': None,
        'problems': _codes(full['problems'], PROBLEMS),
        'counts': {name: len(full.get(key, ())) for name, key in _LISTS.items()},
        'consents': None,
        'facts': {'packageVerified': (full['package'].get('status') == 'verified') if 'package' in full else None,
                  'runtimeIncluded': full.get('runtimeIncluded') is True, 'defaultHome': home == registry.default_home()},
        'notChecked': sorted({_closed(item, NOT_CHECKED) for item in full['notChecked']})}
    output['counts']['usableWorkspaces'] -= output['counts']['unavailableWorkspaces']  # those are listed in both
    output['counts'].update(worktreeRoots=sum(len(row['worktreeRoots']) for row in rows),
                            executionEnabled=sum(row['runtimeEnabled'] is True for row in rows))
    if 'telemetry' in full:
        output['consents'] = {'telemetry': _closed(full['telemetry']['configuredMode'], registry.TELEMETRY_MODES),
                              'systemOne': _closed(full['systemOne']['configuredMode'], registry.SYSTEM_ONE_MODES)}
    if host is not None:
        identifier = host_registry.normalize(host)
        output['host'] = {'name': identifier, 'version': host_version(identifier)}
    if 'opencode' in full:
        output['openCode'] = _codes([*full['opencode']['findings'], *full['opencode']['warnings']], OPENCODE)
    return output
