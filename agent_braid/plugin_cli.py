# SPDX-License-Identifier: AGPL-3.0-only
"""Structured commands backing the plugin onboarding skill."""
from __future__ import annotations
import asyncio
from functools import partial
import json
import os
from pathlib import Path
import platform
import re
import shlex
import sys

from . import __version__, host_registry
from . import git_place
from . import plugin_data
from . import plugin_notices
from . import plugin_registry as registry
from .git_analysis_env import MINIMUM_GIT

_PLUGIN = 'agent-braid@agent-braid'
_COMPANION = 'agent-braid-notify@agent-braid'
_FALLBACK = 'https://github.com/jayanez/agent-braid/blob/develop/docs/tooling/INSTALL.md'
# The setup skill and NATIVE_PLUGINS.md have these two sentences too; a test keeps the three equal.
_RECONNECT_MEANING = ('The session is older than the registry: either the registry could not be used when the session connected '
                      'and is repaired now (`status` of plugin-status), or the workspace or a consent changed after that (code '
                      'of a refused call).')
_RECONNECT_REMEDY = 'Reconnect the Agent Braid MCP server in that session (in Claude Code, `/mcp`) or start a new one.'
_STATUS_HELP = {
    'registry-unusable': 'The registry file cannot be used, so no workspace is served. plugin-status names it in '
                         'registryProblem and doctor gives the repair command in problems. Results are not affected.',
    'reconnect-required': f'{_RECONNECT_MEANING} {_RECONNECT_REMEDY} Doctor reads the registry now and cannot see open '
                          'sessions; plugin-status in each session can.'}


_OPENCODE_REMOVE = "opencode plugin remove '<the exact source in its configuration>'"


def _host_commands(host):
    """Commands of a host that doctor prints and never runs. OpenCode has none: its removal needs the configured source."""
    identifier = host_registry.normalize(host)
    if identifier == 'claude-code':
        return {'connection': 'claude mcp list',
                'update': f'claude plugin marketplace update agent-braid && claude plugin update {_PLUGIN} --scope user',
                'reinstall': f'claude plugin uninstall {_PLUGIN} --scope user && claude plugin install {_PLUGIN} --scope user',
                'remove': f'claude plugin uninstall {_PLUGIN} --scope user && claude plugin marketplace remove agent-braid'}
    if identifier == 'codex':
        return {'connection': 'codex mcp list',
                'reinstall': f'codex plugin remove {_PLUGIN} && codex plugin add {_PLUGIN}',
                'remove': f'codex plugin remove {_PLUGIN}'}
    return {}


def _unsupported_platform() -> str | None:
    """The name of a platform the native plugin does not run on, or None. `install.sh` applies the same rule."""
    system, machine = platform.system(), platform.machine()
    if (system, machine) == ('Darwin', 'arm64'):
        return None
    name = f"{'macOS' if system == 'Darwin' else system} {machine}"
    if (system, machine) != ('Linux', 'x86_64'):
        return name
    library, version = platform.libc_ver()
    if library != 'glibc':
        return f'{name} without glibc'
    return None if tuple(int(part) for part in version.split('.')[:2]) >= (2, 28) else f'{name} with glibc {version}'


def _confirm(question: str) -> bool:
    """One question on standard error, so standard output stays JSON. No answer is a no."""
    print(f'{question} [y/N] ', end='', file=sys.stderr, flush=True)
    try:
        return input().strip().lower() in {'y', 'yes'}
    except (EOFError, KeyboardInterrupt):
        print(file=sys.stderr)
        return False


def _shown(path: str) -> str:
    """A path for the terminal: a name with control characters is escaped."""
    return path if path.isprintable() else ascii(path)


def _printable(text: str, keep: str = '') -> str:
    """Text for the terminal: a character that it would obey or hide, such as an escape, is written as its code."""
    return ''.join(c if c.isprintable() or c in keep else json.dumps(c)[1:-1] for c in text)


def _register(args, home) -> tuple[dict, int]:
    """One step for one repository: show exactly what is registered, ask once, apply that same preview."""
    unsupported = _unsupported_platform()
    if unsupported:
        raise registry.RegistryError(
            f'Unsupported platform: {unsupported}. Nothing was registered. The native plugin runs on macOS on Apple silicon '
            '(arm64) and on Linux x86_64 with glibc 2.28 or later. On other platforms use the Python fallback install: '
            + _FALLBACK)
    plan = registry.plan_registration(home, args.repository or Path('.'))  # not `cwd`, which has no links
    lines = [f"Repository: {plan['sourceRoot']}{' (already registered)' if plan['registered'] else ''}"]
    if plan['gitDirectory']:  # shown with --yes too: the commits and file names that are read are the ones there
        lines.append(f"Its Git data is outside that directory: {_shown(plan['gitDirectory'])}")
    if plan['kept']:
        lines.append(f"Worktrees already registered: {plan['kept']}")
    lines += [f"Worktrees to add: {len(plan['added'])}", *(f'  {path}' for path in plan['added'])]
    if plan['skipped']:
        lines += ['Left out:', *(f"  {_shown(entry['path'])}: {entry['reason']}" for entry in plan['skipped'])]
    lines += [f'Registry: {home / registry.REGISTRY_NAME}',
              'Analysis only: this gives no execution authority and changes no consent and no other repository.']
    print('\n'.join(map(_printable, lines)), file=sys.stderr)
    if plan['complete']:
        status = 'already-registered'
    elif args.dry_run:
        status = 'preview'
    elif args.yes or _confirm('Register this?'):
        registry.apply(home, plan['preview'], plan['preview']['previewDigest'])
        status = 'registered'
    else:
        status = 'cancelled'
    output = {'schema': 'agent-braid-plugin-register/v0.1', 'status': status, 'registryHome': str(home),
              **{key: plan[key] for key in ('sourceRoot', 'workspaceId', 'added', 'skipped')},
              'reconnectRequired': status == 'registered' and plan['preview']['reconnectRequired'],
              'executionAuthorization': False}
    if output['reconnectRequired']:
        output['next'] = f'An open session does not see this registration yet. {_RECONNECT_REMEDY}'
    return output, int(status == 'cancelled')


def _delete_data(args, home) -> tuple[dict, int]:
    """Show everything that Agent Braid keeps, what stays and what blocks it; ask once, delete exactly that."""
    plan = plugin_data.plan(home, args.include)
    areas, blockers = plan['areas'], plan['blockers']
    count = sum(area['files'] for area in areas)
    lines = ['Agent Braid data to delete:' if areas else 'There is no Agent Braid data to delete.']
    for area in areas:
        lines += [f"  {area['name']} ({area['files']} files, {area['bytes']} bytes): {area['holds']}",
                  *(f'    {path}' for path in area['paths'])]
    if plan['kept']:
        lines += ['Found and not deleted:', *(f"  {_shown(entry['path'])}: {entry['reason']}" for entry in plan['kept'])]
    lines += ['Never deleted here: your repositories; the plugin itself; caches, logs and transcripts of the host; files that '
              'you exported; receipts of an old Python installation.']
    if blockers:
        lines += [f'What blocks the deletion ({len(blockers)}). Look at each one, move or remove it yourself, then run this again:',
                  *(f"  {_shown(entry['path'])}: {entry['reason']}" for entry in blockers)]
    print('\n'.join(map(_printable, lines)), file=sys.stderr)
    remaining = []
    if blockers:
        status = 'blocked'
        if not args.dry_run:
            print('plugin refused: Nothing was deleted', file=sys.stderr)
    elif not areas:
        status = 'nothing-to-delete'
    elif args.dry_run:
        status = 'preview'
    elif args.yes or _confirm(f'Close every session that uses Agent Braid first. Delete these {count} files? '
                              'It cannot be undone.'):
        remaining = plugin_data.delete(plan)
        status = 'incomplete' if remaining else 'deleted'
    else:
        status = 'cancelled'
    remove = {name: _host_commands(name).get('remove', _OPENCODE_REMOVE) for name in host_registry.hosts_with('plugin-assets')}
    if any(entry['name'] == 'notices' for entry in areas) or any(Path(entry['path']).parent.name == 'notify' for entry in plan['kept']):
        # The companion is a plugin of its own: it would go on, and write its record again. Not `&&`: it can be gone already.
        remove['claude-code'] = f"claude plugin uninstall {_COMPANION} --scope user; {remove['claude-code']}"
    output = {'schema': 'agent-braid-plugin-delete-data/v0.1', 'status': status, 'registryHome': str(home), 'areas': areas,
              'kept': plan['kept'], 'blockers': blockers, 'remaining': remaining,
              'removePlugin': remove}
    return output, 2 if blockers and not args.dry_run else int(status in {'cancelled', 'incomplete'})


def _hook_error(message):
    from .plugin_hook_check import refuse
    refuse(message)


def add_parser(subparsers):
    parser = subparsers.add_parser('plugin', help='native user-scoped plugin onboarding and MCP')
    commands = parser.add_subparsers(dest='plugin_command', required=True)
    for name in ('register', 'setup', 'discover', 'doctor', 'workspaces', 'serve', 'legacy', 'delete-data', 'hook-check',
                 'notices'):
        command = commands.add_parser(name)
        command.add_argument('--home', type=Path, help='explicit private Agent Braid state root')
        command.add_argument('--plugin-root', type=Path, default=os.environ.get('AGENT_BRAID_PLUGIN_ROOT'), help='installed plugin root, supplied by its launcher')
        if name == 'register':
            command.add_argument('--repository', type=Path, help='any directory of the repository; default: the current one')
        if name in {'register', 'delete-data'}:
            mode = command.add_mutually_exclusive_group()
            mode.add_argument('--dry-run', action='store_true', help='show it; ask nothing and change nothing')
            mode.add_argument('--yes', action='store_true', help='do it without the question')
        if name == 'delete-data':
            command.add_argument('--include', action='append', default=[], choices=plugin_data.LABORATORY,
                                 help='also delete this laboratory store, which is kept otherwise')
        if name == 'hook-check':
            command.error = _hook_error
            command.add_argument('--handler', required=True, choices=('H1', 'H2', 'H3', 'H4', 'H5', 'H6'),
                                 help='registration of the notices companion that runs this; the hook input is on standard input')
        if name == 'notices':
            command.add_argument('--status', action='store_true', help='show the settings and the record as counts; the default')
            command.add_argument('--mode', choices=plugin_notices.MODES, help='what the companion does; off turns it off')
            command.add_argument('--inbox', choices=plugin_notices.SWITCH, help='let the companion report waiting sessions to the local viewer')
            command.add_argument('--inbox-text', choices=plugin_notices.SWITCH, help='send the text of a question to the local viewer, which shows it only with "view serve --inbox-text"')
            command.add_argument('--reset', action='store_true', help='remove the mode and both switches, as after a new install')
        if name in {'setup', 'workspaces'}:
            command.add_argument('--source-root', type=Path, action='append', default=[])
            command.add_argument('--remove', action='append', default=[])
            command.add_argument('--apply', action='store_true')
            command.add_argument('--preview-digest')
            mode = command.add_mutually_exclusive_group()
            mode.add_argument('--enable-runtime', dest='runtime', action='store_const', const=True, default=None)
            mode.add_argument('--disable-runtime', dest='runtime', action='store_const', const=False)
            command.add_argument('--grant-store', type=Path)
            command.add_argument('--worktree-root', type=Path, action='append', default=[])
        if name == 'setup':
            command.add_argument('--telemetry', choices=('off', 'local'), help='persist plugin MCP local telemetry consent; default off')
            command.add_argument('--system-one', choices=('off', 'shadow', 'advise'), help='persist plugin MCP System One consent; advise needs an owner go per decision point; default off')
            command.add_argument('--lightning', choices=('off', 'lab'), help='persist Braid Lightning laboratory consent; default off')
            command.add_argument('--prune-stale', action='store_true', help='preview removing missing worktree roots and dropping unsafe workspace registrations')
        if name == 'legacy':
            command.add_argument('--host', type=host_registry.input_type('plugin-assets'),
                                 choices=host_registry.stored('plugin-assets'), required=True)
            command.add_argument('--receipt', type=Path)
            command.add_argument('--destination', type=Path, help='explicit alternate legacy host root')
            command.add_argument('--apply', action='store_true')
            command.add_argument('--preview-digest')
            command.add_argument('--source-checkout-assets', action='store_true', help='explicit development-only legacy asset lookup')
        if name == 'doctor':
            command.add_argument('--host', type=host_registry.input_type('plugin-assets'),
                                 choices=host_registry.stored('plugin-assets'),
                                 help='name the commands of this host; opencode also adds read-only skill and server collision findings')
            command.add_argument('--project', type=Path, help='with --host opencode, also scan this project directory')
            command.add_argument('--support', action='store_true',
                                 help='print a report that can be given to somebody who helps: only versions, codes, counts and yes or no; '
                                      'with --host it also runs that host with --version')
        if name == 'discover':
            command.add_argument('--search-root', type=Path, action='append', default=[])
            command.add_argument('--current', type=Path)
            command.add_argument('--max-entries', type=int, default=2000)
            command.add_argument('--max-depth', type=int, default=4)


def _doctor(args, home):
    """The diagnosis with one verdict and, for every problem, the next command. It reads only and runs only git.

    `--support` runs one command more, the host with `--version`, and shows a closed summary in place of this report."""
    if args.project and args.host != 'opencode':
        raise registry.RegistryError('--project requires --host opencode')
    from .plugin_mcp import SCHEMA, PluginRouter, _plugin_version
    root = Path(args.plugin_root) if args.plugin_root else None
    cli = str(root / 'launch') if root else 'agent-braid'
    commands = _host_commands(args.host)
    problems = []

    def plugin(name, *argv):
        return shlex.join([cli, 'plugin', name, '--home', str(home), *argv])

    def problem(code, summary, command, severity='action-required'):
        problems.append({'code': code, 'severity': severity, 'summary': summary, 'next': command})

    # The one registration command doctor suggests: it runs from inside the repository and shows a preview.
    register = plugin('setup', '--source-root') + ' "$(git rev-parse --show-toplevel)"'

    git = registry.git_version()
    if git is None:
        problem('git-unavailable', 'Git was not found on PATH or does not run',
                'xcode-select --install' if sys.platform == 'darwin' else
                'install the git package with the system package manager, for example: sudo apt-get install git', 'failed')
    elif not (number := re.match(r'(\d+)\.(\d+)', git)):
        problem('git-version-unreadable', 'Git runs, but its answer to git --version has no version number that doctor can read, '
                'so nothing says that it is 2.31 or later',
                'put a Git 2.31 or later first on PATH whose git --version starts with "git version" and the number', 'failed')
    elif tuple(map(int, number.groups())) < MINIMUM_GIT:
        problem('git-too-old', f'Git {git} is too old: before 2.31 it does not know the variables that turn off the hooks and '
                'the file system monitor of a repository, so an analysis can start them',
                'install Git 2.31 or later and put it first on PATH', 'failed')
    try:
        registry.inspect_registry(home)
    except registry.MigrationRequired:
        output = PluginRouter(home, root).status()  # a status of its own, answered below
    except registry.RegistryError as exc:
        newer = isinstance(exc, registry.RegistryNewer)
        problem('registry-newer' if newer else 'registry-unusable', f"{exc}: {exc.repair['path']}; {exc.repair['note']}",
                (newer and commands.get('update')) or exc.repair['command'], 'failed')
        output = {'schema': SCHEMA, 'version': __version__, 'pluginVersion': _plugin_version(root),
                  'status': 'registry-unusable', 'registryHome': str(home), 'bundledCli': cli if root else None,
                  'executionAuthorization': False}
    else:
        output = PluginRouter(home, root).status()
        for repair in registry.state_repairs(home, output['workspaces']):
            problem('state-not-private', f"{repair['path']}: {repair['note']}; until then setup refuses every change",
                    repair['command'])
    output.update(gitAvailable=git is not None, gitVersion=git)

    if output['status'] == 'migration-required':
        problem('migration-required', 'The registry has the v0.1 format; preview its migration, then apply its digest',
                plugin('setup', '--telemetry', 'off'))
    if output.get('unsafeWorkspaces') or output.get('staleWorktreeRoots'):
        problem('registry-prune', 'The registry holds unsafe workspaces, which are not served, or deleted worktrees; '
                'preview their removal, then apply its digest', plugin('setup', '--prune-stale'))
    rows = {row['workspaceId']: row for row in output.get('workspaces', ())}
    for entry in output.get('unavailableWorkspaces', ()):
        row = rows[entry['workspaceId']]
        if Path(row['sourceRoot']).is_dir() and not Path(row['resultRoot']).is_dir():
            problem('results-missing', f"The result directory of {row['sourceRoot']} is missing; preview its registration "
                    'again, then apply its digest', plugin('setup', '--source-root', row['sourceRoot']))
        else:
            problem('workspace-unavailable', f"The registered repository {row['sourceRoot']} is missing or its configuration "
                    'is rejected; restore it, or preview its removal, then apply its digest (results are kept)',
                    plugin('workspaces', '--remove', row['workspaceId']))
    check_place = registry.confirmed_place if git is not None else partial(git_place.place, configured=True)
    for row in rows.values():
        for path in (row['sourceRoot'], *row['worktreeRoots']):
            try:
                if os.path.lexists(Path(path, '.git')):
                    check_place(Path(path))
            except registry.GitTimeout as exc:
                check_place = partial(git_place.place, configured=True)  # one wait is enough: from here on, the files only
                problem('git-timeout', f'{exc}. Git was not asked about the roots after it', plugin('doctor'))
            except registry.GitRefuses as exc:
                problem('git-refuses', str(exc), shlex.join(['git', '-C', path, 'status']))
            except git_place.Elsewhere as exc:
                reason = f'is not read: {exc}{registry.place_remedy(exc)}'
                if path == row['sourceRoot']:
                    problem('git-data-elsewhere', f'The registered directory {path} {reason}. If you do not know why, '
                            'preview its removal, then apply its digest (results are kept)',
                            plugin('workspaces', '--remove', row['workspaceId']))
                else:
                    problem('git-data-elsewhere', f"The registered worktree {path} of {row['sourceRoot']} {reason}. "
                            'The rest of the workspace is read as before', plugin('workspaces'))
    if output['status'] == 'setup-required':
        problem('no-usable-workspace' if rows or output['unsafeWorkspaces'] else 'setup-required',
                'No registered repository can be used; from a repository, preview its registration, then apply its digest. '
                'plugin register does it in one step, worktrees included, with one question'
                + (f'. {registry.COPY_NOTE}' if registry.copy_without_registry(home) else
                   f'. {registry.EARLIER_NOTE}' if registry.earlier_without_registry(home) else ''), register)

    output['notChecked'] = ['host-connection']
    if root:
        from .plugin_package import verify_package
        try:
            output['package'] = verify_package(root)
        except (ValueError, OSError) as exc:
            output['package'] = {'status': 'failed', 'reason': str(exc)}
            problem('package-invalid', f'The installed package is not the published one: {exc}',
                    commands.get('reinstall', 'reinstall Agent Braid with the plugin manager of the host'), 'failed')
    else:
        output['notChecked'].append('package')
    if args.host == 'opencode':
        from . import plugin_opencode
        output['opencode'] = plugin_opencode.diagnose(args.project, root)
        for finding in output['opencode']['findings']:
            for remedy in finding.get('remedies', ()):
                problem('duplicate-plugin-source', f"OpenCode loads this plugin from {len(finding['sources'])} sources; keep one", remedy)
    if args.host and root:  # without a package, a standalone installation is the only one and no duplicate
        from . import plugin_duplicates
        found, complete = plugin_duplicates.find(
            args.host, root, lambda receipt: plugin('legacy', '--host', args.host, '--receipt', receipt), args.project)
        for item in found:
            problem(*item)
        if not complete:
            output['notChecked'].append('standalone-installation')
    if commands:
        output['host'] = {'name': args.host, 'connectionCommand': commands['connection']}
    output.update(problems=problems, statusHelp=_STATUS_HELP)
    severities = {item['severity'] for item in problems}
    output['verdict'] = next((level for level in ('failed', 'action-required') if level in severities), 'ok')
    return output


def run(args):
    if args.plugin_command == 'hook-check':  # before anything that can fail: a hook never gets an error
        from .plugin_hook_check import main as hook_check
        return hook_check(args.handler, args.home)
    code = 0
    try:
        if args.plugin_command == 'serve':  # it starts also without a usable data directory, and says why
            from .plugin_mcp import serve
            asyncio.run(serve(args.home, args.plugin_root))
            return 0
        home = registry.home_path(args.home)
        if args.plugin_command == 'legacy':
            from . import plugin_legacy
            if args.receipt is None:
                if args.apply or args.preview_digest:
                    raise registry.RegistryError('Select a receipt before migration')
                output = plugin_legacy.inventory(args.host, args.destination)
            else:
                if args.apply and not args.preview_digest:
                    raise registry.RegistryError('Migration apply requires the exact preview digest')
                output = plugin_legacy.migrate(args.host, args.receipt, destination=args.destination,
                    digest=args.preview_digest, do_apply=args.apply, source_checkout=args.source_checkout_assets)
        elif args.plugin_command == 'register':
            output, code = _register(args, home)
        elif args.plugin_command == 'delete-data':
            output, code = _delete_data(args, home)
        elif args.plugin_command == 'notices':
            output = plugin_notices.run(args, home)
        elif args.plugin_command == 'discover':
            output = registry.discover(home, args.search_root, current=args.current,
                                      max_entries=args.max_entries, max_depth=args.max_depth)
        elif args.plugin_command == 'doctor':
            output = _doctor(args, home)
            code = 1 if output['verdict'] == 'failed' else 0
            if args.support:
                from . import plugin_support
                output = plugin_support.report(output, args.host, home, _unsupported_platform() is None)
        elif args.plugin_command == 'workspaces' and not (args.source_root or args.remove):
            if args.apply or args.preview_digest or args.runtime is not None or args.grant_store or args.worktree_root:
                raise registry.RegistryError('Choose explicit source roots for configuration changes')
            found = registry.inspect_registry(home)
            output = dict(found['value'], **{key: found[source] for key, source in
                          (('staleWorktreeRoots', 'stale'), ('unsafeWorkspaces', 'quarantined')) if found[source]})
        else:
            telemetry = getattr(args, 'telemetry', None)
            system_one = getattr(args, 'system_one', None)
            prune = getattr(args, 'prune_stale', False)
            lightning = getattr(args, 'lightning', None)
            if not (args.source_root or args.remove or telemetry or system_one or prune or lightning):
                raise registry.RegistryError('Select repositories first with discover or --source-root, or choose --telemetry, --system-one, --lightning or --prune-stale')
            if args.grant_store and args.runtime is not True:
                raise registry.RegistryError('--grant-store requires explicit --enable-runtime')
            if args.runtime is not None and len(args.source_root) != 1:
                raise registry.RegistryError('Configure runtime for one explicit workspace at a time')
            preview = registry.plan_setup(home, args.source_root, remove=args.remove,
                runtime=args.runtime, grant_store=args.grant_store, worktree_roots=args.worktree_root,
                telemetry=telemetry, system_one=system_one, prune_stale=prune, lightning=lightning)
            output = registry.apply(home, preview, args.preview_digest) if args.apply else preview
        # Outside its strings, the only character of this JSON that is not printable is the line end.
        print(_printable(json.dumps(output, ensure_ascii=False, sort_keys=True, indent=2), '\n'))
        return code
    except (ValueError, OSError, RuntimeError, ImportError) as exc:
        print(f'plugin refused: {_printable(str(exc))}', file=sys.stderr)
        repair = getattr(exc, 'repair', None)
        if repair:
            print(f"{_printable(repair['path'])}: {repair['note']}\nnext: {repair['command']}", file=sys.stderr)
        return 2
