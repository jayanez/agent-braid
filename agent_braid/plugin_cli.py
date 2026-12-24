# SPDX-License-Identifier: AGPL-3.0-only
"""Structured commands backing the plugin onboarding skill."""
from __future__ import annotations
import asyncio
import json
import os
from pathlib import Path
import shlex
import sys

from . import __version__, host_registry
from . import plugin_registry as registry

_PLUGIN = 'agent-braid@agent-braid'


def _host_commands(host):
    """Commands of a host that doctor prints and never runs. OpenCode has none: its removal needs the configured source."""
    identifier = host_registry.normalize(host)
    if identifier == 'claude-code':
        return {'connection': 'claude mcp list',
                'update': f'claude plugin marketplace update agent-braid && claude plugin update {_PLUGIN} --scope user',
                'reinstall': f'claude plugin uninstall {_PLUGIN} --scope user && claude plugin install {_PLUGIN} --scope user'}
    if identifier == 'codex':
        return {'connection': 'codex mcp list',
                'reinstall': f'codex plugin remove {_PLUGIN} && codex plugin add {_PLUGIN}'}
    return {}


def add_parser(subparsers):
    parser = subparsers.add_parser('plugin', help='native user-scoped plugin onboarding and MCP')
    commands = parser.add_subparsers(dest='plugin_command', required=True)
    for name in ('setup', 'discover', 'doctor', 'workspaces', 'serve', 'legacy'):
        command = commands.add_parser(name)
        command.add_argument('--home', type=Path, help='explicit private Agent Braid state root')
        command.add_argument('--plugin-root', type=Path, default=os.environ.get('AGENT_BRAID_PLUGIN_ROOT'), help='installed plugin root, supplied by its launcher')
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
        if name == 'discover':
            command.add_argument('--search-root', type=Path, action='append', default=[])
            command.add_argument('--current', type=Path)
            command.add_argument('--max-entries', type=int, default=2000)
            command.add_argument('--max-depth', type=int, default=4)


def _doctor(args, home):
    """The diagnosis with one verdict and, for every problem, the next command. It reads only and runs only git."""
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
    try:
        registry.inspect_registry(home)
    except registry.MigrationRequired:
        pass  # the router reports it as a status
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
    if output['status'] == 'setup-required':
        problem('no-usable-workspace' if rows or output['unsafeWorkspaces'] else 'setup-required',
                'No registered repository can be used; from a repository, preview its registration, then apply its digest',
                register)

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
    if commands:
        output['host'] = {'name': args.host, 'connectionCommand': commands['connection']}
    output['problems'] = problems
    severities = {item['severity'] for item in problems}
    output['verdict'] = next((level for level in ('failed', 'action-required') if level in severities), 'ok')
    return output


def run(args):
    code = 0
    try:
        home = registry.home_path(args.home)
        if args.plugin_command == 'serve':
            from .plugin_mcp import serve
            asyncio.run(serve(home, args.plugin_root))
            return 0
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
        elif args.plugin_command == 'discover':
            output = registry.discover(home, args.search_root, current=args.current,
                                      max_entries=args.max_entries, max_depth=args.max_depth)
        elif args.plugin_command == 'doctor':
            output = _doctor(args, home)
            code = 1 if output['verdict'] == 'failed' else 0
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
        print(json.dumps(output, ensure_ascii=False, sort_keys=True, indent=2))
        return code
    except (ValueError, OSError, RuntimeError, ImportError) as exc:
        print(f'plugin refused: {exc}', file=sys.stderr)
        repair = getattr(exc, 'repair', None)
        if repair:
            print(f"{repair['path']}: {repair['note']}\nnext: {repair['command']}", file=sys.stderr)
        return 2
