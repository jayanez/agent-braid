# SPDX-License-Identifier: AGPL-3.0-only
"""Explicit local telemetry management, independent of host/provider execution."""
from __future__ import annotations

import json
from pathlib import Path
import sys


def add_parser(subparsers):
    parser = subparsers.add_parser('telemetry', help='local numeric telemetry; no automatic upload')
    commands = parser.add_subparsers(dest='telemetry_command', required=True)
    for name in ('status', 'report', 'export', 'merge', 'purge'):
        command = commands.add_parser(name, help=f'{name} local aggregates')
        command.add_argument('--format', choices=('text', 'json'), default='text')
        if name in {'export', 'merge'}:
            command.add_argument('file', type=Path, help='explicit local batch file; export requires a private destination outside repositories')
        if name == 'purge':
            command.add_argument('--yes', action='store_true', help='delete it; without this option the command only says what it would delete')
    audit = commands.add_parser('audit-logs', help='read-only comparison of this plugin\'s host MCP logs with the local store')
    audit.add_argument('--format', choices=('text', 'json'), default='text')
    audit.add_argument('--cache-root', type=Path, help='host CLI cache root; default is the standard per-user location')
    audit.add_argument('--since', help='first UTC date, YYYY-MM-DD; default the last seven days')


def _run_audit(args) -> int:
    """Read-only (SPEC-086 OQ-1): no store lock or retention pass; refusals are structured."""
    import datetime
    from . import telemetry_audit

    def refuse(reason: str) -> int:
        print(json.dumps({'schema': telemetry_audit.SCHEMA, 'status': 'refused', 'reason': reason,
                          'executionAuthorization': False}, sort_keys=True))
        return 2
    try:
        since = datetime.date.fromisoformat(args.since).isoformat() if args.since else None
    except ValueError:
        return refuse('invalid-date')
    try:
        report = telemetry_audit.read_store_report()
    except (ValueError, OSError):  # unusable store (sqlite errors become ValueError); never echoed
        report = None  # reconciliation is then reported as unavailable, never as success
    spans = telemetry_audit.span_section()
    try:
        result = telemetry_audit.audit(args.cache_root or telemetry_audit.default_cache_root(), report,
                                       since=since, spans=spans)
    except (ValueError, OSError):
        return refuse('logs-unreadable')
    print(json.dumps(result, sort_keys=True, indent=2) if args.format == 'json' else telemetry_audit.render_text(result))
    return 0


def _refuse_purge(store) -> int:
    """`purge` without its confirmation: say what it would delete and where, and delete nothing."""
    files = store.purgeable()
    print('local telemetry purge refused: nothing was deleted, because it needs the option --yes', file=sys.stderr)
    if files:
        print(f'It would delete, in {store.directory}:', file=sys.stderr)
        for name, size in files:
            print(f'  {name} ({size} bytes)', file=sys.stderr)
        print('That is every daily counter of the last 30 days, also what was merged and what was not exported yet. '
              'It cannot be undone.', file=sys.stderr)
    else:
        print(f'There is nothing to delete now in {store.directory}', file=sys.stderr)
    return 2


def run(args) -> int:
    if args.telemetry_command == 'audit-logs':
        return _run_audit(args)
    from .tooling_telemetry import Store
    store = None
    try:
        store = Store()
        if args.telemetry_command == 'purge' and not args.yes:
            return _refuse_purge(store)
        method = getattr(store, args.telemetry_command)
        output = method(args.file) if args.telemetry_command in {'export', 'merge'} else method()
        if args.format == 'json':
            print(json.dumps(output, sort_keys=True, indent=2))
        elif args.telemetry_command == 'report':
            print('Local telemetry: daily aggregates, 30-day retention, manual export only')
            for row in output['rows']:
                print(' '.join(str(row[k]) for k in ('day', 'surface', 'operation', 'outcome', 'metric', 'bucket', 'count')))
            print(f"Known collector failures (this process only): {output['knownCollectorFailuresThisProcess']}")
            print(f"Known pending export calls discarded: {output['knownPendingExportCallsDiscarded']}")
            print('Unobserved losses: unknown')
            for limit in output['limits']:
                print(limit)
        else:
            print(json.dumps(output, sort_keys=True, indent=2))
        return 0
    except (ValueError, OSError, ImportError):
        # No exception payload or source data. The store directory is named here only: this command runs in the user's terminal.
        print('local telemetry refused: invalid batch, unsafe/unavailable storage or local capacity limit; '
              + (f'store directory: {store.directory}' if store else
                 'AGENT_BRAID_HOME is set and is not an absolute path'), file=sys.stderr)
        return 2
