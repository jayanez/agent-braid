# SPDX-License-Identifier: AGPL-3.0-only
"""SPEC-047 T012: read-only host-log audit; synthetic fixtures only, never the real logs or store."""
from contextlib import redirect_stderr, redirect_stdout
import datetime
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from agent_braid import telemetry_audit as audit
from agent_braid import tooling_telemetry_cli

TODAY = datetime.date(2026, 11, 3)
SALT = b'fixed-salt'
FAIL_TAIL = ('{"evidenceRefs":[],"limits":["x"],"operation":"%s","provenance":{"executionAuthorization":[REDACTED]},'
             '"result":null,"schemaVersion":"agent-braid-plugin/v0.2","status":"%s","summary":"%s","workspaceId":null}')
GENERIC = 'Plugin request refused: check workspace, arguments, registry and reconnect state'


def line(kind, text, stamp='2026-11-02T10:00:00.000Z', session='session-a', cwd='/Users/secret/other-repo'):
    return json.dumps({kind: text, 'timestamp': stamp, 'sessionId': session, 'cwd': cwd})


def failure(tool, summary, status='refused', **kwargs):
    return line('debug', f"Tool '{tool}' failed after 0s: " + FAIL_TAIL % (tool, status, summary), **kwargs)


def report_rows(*rows):
    keys = ('day', 'surface', 'operation', 'outcome', 'metric', 'bucket', 'count')
    return {'rows': [dict(zip(keys, row)) for row in rows]}


class Fixture(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.cache = Path(self._tmp.name) / 'claude-cli-nodejs'

    def write(self, project, lines, name='2026-11-02T10-00-00-000Z.jsonl', directory=audit.LOG_DIR_NAME):
        path = self.cache / project / directory / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text('\n'.join(lines) + '\n')
        return path

    def read(self, since='2026-11-01'):
        return audit.read_logs(self.cache, since, SALT)


class ReadLogsTests(Fixture):
    def test_calls_outcomes_and_failure_classes_per_day(self):
        self.write('-p1', [
            line('debug', 'Calling MCP tool: analyze-work'), line('debug', "Tool 'analyze-work' completed successfully in 5ms"),
            line('debug', 'Calling MCP tool: analyze-work'), failure('analyze-work', GENERIC),
            line('debug', 'Calling MCP tool: analyze-work'), failure('analyze-work', 'analyze-work refused: Git analysis request shape is invalid'),
            line('debug', 'Calling MCP tool: analyze-work'),
            line('debug', 'Calling MCP tool: never-heard-of-it'), failure('never-heard-of-it', 'boom', status='error'),
            line('error', FAIL_TAIL % ('analyze-work', 'refused', GENERIC)),  # duplicate error line is not counted
        ])
        day = self.read()['days']['2026-11-02']
        self.assertEqual(day['calls']['analyze-work'], {'calls': 4, 'ok': 1, 'refused': 2, 'error': 0, 'unfinished': 1})
        self.assertEqual(day['calls']['other'], {'calls': 1, 'ok': 0, 'refused': 0, 'error': 1, 'unfinished': 0})
        self.assertEqual(day['callFailureClasses'], {'router-refused': 1, 'request-shape': 1, 'other': 1})

    def test_startup_refusals_are_deduplicated_per_session_and_hash_session_ids(self):
        message = 'plugin refused: Unsafe worktree root\n'
        self.write('-p1', [
            line('debug', 'stderr of the stdio server before restarting it: ' + message),
            line('error', 'Server stderr: ' + message),
            line('debug', 'Connection failed after 2495ms, 2495ms of it awake (CONNECTION_CLOSED): Connection closed'),
            line('error', 'Connection failed (CONNECTION_CLOSED): Connection closed'),
            line('error', 'Server stderr: ' + message, session='session-b'),
        ])
        result = self.read()
        day = result['days']['2026-11-02']
        self.assertEqual(day['startupRefusals'], {'registry-unsafe-path': 2})
        self.assertEqual(day['connectionFailures'], 1)
        self.assertEqual(day['startupRefusalSessionCount'], 2)
        hashes = day['startupRefusalSessions']
        self.assertEqual(len(hashes), 2)
        text = json.dumps(result)
        for secret in ('session-a', 'session-b', '/Users/secret', 'Unsafe worktree', 'other-repo', '-p1'):
            self.assertNotIn(secret, text)
        self.assertEqual(self.read()['days']['2026-11-02']['startupRefusalSessions'], hashes)  # same salt: stable

    def test_only_the_plugin_log_directory_is_read(self):
        decoy = [line('debug', 'Calling MCP tool: analyze-work')]
        self.write('-p1', decoy, directory='mcp-logs-other-server')
        self.write('-p1', decoy, name='notes.txt')
        self.assertEqual(self.read()['days'], {})
        self.assertEqual(self.read()['filesRead'], 0)

    def test_symlinks_malformed_and_oversize_input_are_skipped_not_followed(self):
        real = self.write('-p1', [line('debug', 'Calling MCP tool: analyze-work')])
        outside = Path(self._tmp.name) / 'outside.jsonl'
        outside.write_text(line('debug', 'Calling MCP tool: workspaces') + '\n')
        (real.parent / 'link.jsonl').symlink_to(outside)
        (self.cache / '-linked').symlink_to(self.cache / '-p1')
        self.write('-p2', ['not json', '[1]', json.dumps({'debug': 5, 'timestamp': 'x', 'sessionId': 's'}),
                           line('debug', 'Calling MCP tool: status', stamp='garbage')], name='bad.jsonl')
        big = self.write('-p3', [line('debug', 'Calling MCP tool: verify')], name='big.jsonl')
        big.write_bytes(b'x' * (audit.MAX_FILE_BYTES + 10))
        result = self.read()
        self.assertEqual(list(result['days']['2026-11-02']['calls']), ['analyze-work'])
        self.assertEqual(result['linesSkipped'], 4)
        self.assertEqual(result['filesSkipped'], 1)
        self.assertTrue(result['truncated'])

    def test_since_filters_days_and_missing_root_is_empty(self):
        self.write('-p1', [line('debug', 'Calling MCP tool: workspaces', stamp='2026-10-01T00:00:00.000Z'),
                           line('debug', 'Calling MCP tool: workspaces', stamp='2026-11-02T00:00:00.000Z')])
        self.assertEqual(list(self.read('2026-11-01')['days']), ['2026-11-02'])
        self.assertEqual(audit.read_logs(self.cache / 'missing', '2026-01-01', SALT)['days'], {})

    def test_failure_and_startup_classification_use_fixed_phrases(self):
        self.assertEqual(audit.classify_call_failure('Registry changed: reconnect the MCP'), 'reconnect-required')
        self.assertEqual(audit.classify_call_failure('Worktree is outside the operator-configured allowlist'), 'worktree-allowlist')
        self.assertEqual(audit.classify_call_failure('analyze-work refused: Tool arguments do not match the declared input schema'), 'arguments-invalid')
        self.assertEqual(audit.classify_call_failure('anything else'), 'other')
        self.assertIn(audit.classify_call_failure(GENERIC), audit.CALL_CLASSES)
        for message, expected in (('Unsafe worktree root', 'registry-unsafe-path'), ('Malformed workspace registry', 'registry-shape'),
                                  ('registry must migrate', 'migration-required'), ('Runtime requires a grant store', 'grant-missing'),
                                  ('zzz', 'other')):
            self.assertEqual(audit.classify_startup(message), expected)
        self.assertTrue(set(audit.classify_startup(m) for m in ('Unsafe', 'q')) <= set(audit.STARTUP_CLASSES))


class ReconcileTests(Fixture):
    def days(self, calls, failed=0):
        self.write('-p1', [x for _ in range(calls) for x in (line('debug', 'Calling MCP tool: analyze-work'),)]
                   + [failure('analyze-work', GENERIC) for _ in range(failed)])
        return self.read()['days']

    def test_gap_between_log_and_store_is_flagged(self):
        result = audit.reconcile(self.days(12, failed=5), report_rows(
            ('2026-11-02', 'mcp', 'analyze-work', 'ok', 'calls', 'all', 8), ('2026-11-02', 'mcp', 'analyze-work', 'refused', 'calls', 'all', 1)), TODAY)
        row = result['rows'][0]
        self.assertEqual((row['logCalls'], row['storeCalls'], row['callGap'], row['failedGap'], row['flagged']), (12, 9, 3, 4, True))
        self.assertEqual(result['flagged'], 1)
        self.assertEqual(result['status'], 'compared')

    def test_matching_counts_are_not_flagged_and_unavailable_store_is_never_success(self):
        days = self.days(2)
        match = audit.reconcile(days, report_rows(('2026-11-02', 'mcp', 'analyze-work', 'ok', 'calls', 'all', 2)), TODAY)
        self.assertEqual(match['flagged'], 0)
        self.assertEqual(audit.reconcile(days, None, TODAY), {'status': 'unavailable', 'rows': [], 'flagged': 0})
        # Consent off (no store) and consent local with an empty store both give no rows: unavailable, never a gap.
        for report in (report_rows(), {'rows': []}):
            empty = audit.reconcile(days, report, TODAY)
            self.assertEqual((empty['status'], empty['reason'], empty['flagged'], empty['rows']), ('unavailable', 'store-empty', 0, []))

    def test_days_beyond_store_retention_are_not_flagged(self):
        self.write('-p1', [line('debug', 'Calling MCP tool: workspaces', stamp='2026-09-01T00:00:00.000Z')])
        row = audit.reconcile(self.read('2026-08-01')['days'], report_rows(('2026-11-02', 'mcp', 'workspaces', 'ok', 'calls', 'all', 1)), TODAY)['rows'][0]
        self.assertFalse(row['inStoreRetention'])
        self.assertFalse(row['flagged'])

    def test_store_only_day_is_flagged_and_sessions_beyond_cap_are_counted(self):
        self.write('-p1', [line('error', 'Server stderr: plugin refused: Unsafe worktree root\n', session=f's{i}')
                           for i in range(audit.MAX_SESSION_HASHES + 5)])
        days = self.read()['days']
        self.assertEqual(days['2026-11-02']['startupRefusalSessionCount'], audit.MAX_SESSION_HASHES + 5)
        self.assertEqual(len(days['2026-11-02']['startupRefusalSessions']), audit.MAX_SESSION_HASHES)
        result = audit.reconcile(days, report_rows(('2026-11-01', 'mcp', 'workspaces', 'ok', 'calls', 'all', 3)), TODAY, '2026-11-01')
        self.assertEqual([(r['day'], r['callGap'], r['flagged']) for r in result['rows']], [('2026-11-01', -3, True)])

    def test_byte_budget_skips_files_before_reading(self):
        self.write('-p1', [line('debug', 'Calling MCP tool: status')])
        with patch.object(audit, 'MAX_TOTAL_BYTES', 10):
            result = self.read()
        self.assertEqual((result['filesRead'], result['filesSkipped'], result['truncated']), (0, 1, True))
        self.assertEqual(result['days'], {})

    def test_serve_start_refusals_are_compared_with_startup_refusal_sessions(self):
        self.write('-p1', [line('error', 'Server stderr: plugin refused: Unsafe worktree root\n')])
        result = audit.reconcile(self.read()['days'], report_rows(
            ('2026-11-02', 'lifecycle', 'serve-start', 'refused', 'calls', 'all', 1)), TODAY)
        self.assertEqual(result['startup'], [{'day': '2026-11-02', 'logStartupRefusalSessions': 1, 'storeServeStartRefused': 1}])


class AuditAndCliTests(Fixture):
    def test_alerts_summary_and_text_render(self):
        self.write('-p1', [line('error', 'Server stderr: plugin refused: Unsafe worktree root\n'),
                           line('debug', 'Calling MCP tool: analyze-work'), failure('analyze-work', GENERIC)])
        result = audit.audit(self.cache, report_rows(), today=TODAY, since='2026-11-01', salt=SALT)
        self.assertEqual(result['alerts'], ['startup-refusals', 'store-empty'])
        self.assertEqual(result['summary']['startupRefusals'], 1)
        self.assertEqual(result['cannotSee'], list(audit.CANNOT_SEE))
        text = audit.render_text(result)
        self.assertIn('Reconciliation: unavailable', text)
        self.assertIn('Telemetry cannot see:', text)
        self.assertNotIn('/Users/secret', text)

    def test_no_cache_root_reports_logs_unavailable(self):
        result = audit.audit(None, None, today=TODAY)
        self.assertFalse(result['logsAvailable'])
        self.assertEqual(result['reconciliation']['status'], 'unavailable')
        self.assertEqual(result['since'], '2026-10-28')

    def test_store_calls_without_logs_are_not_a_gap(self):
        report = report_rows(('2026-11-02', 'mcp', 'analyze-work', 'ok', 'calls', 'all', 3))
        self.cache.mkdir(parents=True, exist_ok=True)
        link = Path(self._tmp.name) / 'link'
        link.symlink_to(self.cache)
        for cache_root in (None, self.cache / 'missing', link):
            with self.subTest(cache_root=cache_root):
                result = audit.audit(cache_root, report, today=TODAY)
                self.assertFalse(result['logsAvailable'])
                self.assertEqual((result['alerts'], result['reconciliation']['status'], result['reconciliation']['reason']),
                                 ([], 'unavailable', 'logs-unavailable'))
        self.assertEqual(audit.audit(None, report_rows(), today=TODAY)['alerts'], ['store-empty'])

    def run_cli(self, *argv):
        parser = __import__('argparse').ArgumentParser()
        tooling_telemetry_cli.add_parser(parser.add_subparsers(dest='command', required=True))
        args = parser.parse_args(['telemetry', 'audit-logs', *argv])
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = tooling_telemetry_cli.run(args)
        return code, out.getvalue(), err.getvalue()

    def test_cli_json_uses_store_report_and_never_writes(self):
        self.write('-p1', [line('debug', 'Calling MCP tool: workspaces')])
        before = sorted(p.name for p in Path(self._tmp.name).rglob('*'))
        with patch.object(audit, 'read_store_report', return_value=report_rows()), \
                patch.object(audit, 'span_section', return_value={'status': 'not-read'}):
            code, out, _ = self.run_cli('--cache-root', str(self.cache), '--since', '2026-11-01', '--format', 'json')
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)['schema'], audit.SCHEMA)
        self.assertEqual(sorted(p.name for p in Path(self._tmp.name).rglob('*')), before)

    def test_cli_degrades_when_store_is_unusable_and_refuses_bad_date(self):
        self.write('-p1', [line('debug', 'Calling MCP tool: workspaces')])
        with patch.object(audit, 'read_store_report', side_effect=ValueError('private path')), \
                patch.object(audit, 'span_section', return_value={'status': 'not-read'}):
            code, out, _ = self.run_cli('--cache-root', str(self.cache), '--since', '2026-11-01', '--format', 'json')
        self.assertEqual(json.loads(out)['reconciliation']['status'], 'unavailable')
        code, out, err = self.run_cli('--since', 'yesterday')
        self.assertEqual(code, 2)
        self.assertEqual(json.loads(out), {'schema': audit.SCHEMA, 'status': 'refused', 'reason': 'invalid-date',
                                           'executionAuthorization': False})  # SPEC-086 OQ-1: structured
        self.assertNotIn('yesterday', out + err)


class SpanAuditTests(unittest.TestCase):
    """SPEC-086 T009 (procedure_011, procedure_014): the narrowed audit-logs route is read-only."""

    def setUp(self):
        from agent_braid import harness_otel, harness_otel_store, tooling_telemetry
        self.otel, self.spans_mod, self.telemetry = harness_otel, harness_otel_store, tooling_telemetry
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve() / 'home'
        self.home.mkdir(mode=0o700)
        env = patch.dict(os.environ, {'HOME': str(self.home), 'AGENT_BRAID_HOME': ''})
        env.start()
        self.addCleanup(env.stop)
        today = tooling_telemetry.today()
        with patch.object(tooling_telemetry, 'today', return_value=today - datetime.timedelta(days=40)):
            tooling_telemetry.Store().record('cli', 'analyze', 'ok', 3)  # expired by now: kept on disk
        tooling_telemetry.Store().record('cli', 'analyze', 'ok', 3)
        store = harness_otel_store.SpanStore()
        for n in range(2):
            store.write(harness_otel.serialize([], service_version=f'0.1.{n}', resource={'host.name': 'x'}))
        self.cache = self.home / 'cache'
        self.cache.mkdir()

    def snapshot(self):
        root = self.home / '.local'
        return sorted((str(p.relative_to(root)), p.read_bytes() if p.is_file() else None) for p in root.rglob('*'))

    def run_cli(self, *argv):
        parser = __import__('argparse').ArgumentParser()
        tooling_telemetry_cli.add_parser(parser.add_subparsers(dest='command', required=True))
        args = parser.parse_args(['telemetry', 'audit-logs', '--format', 'json', '--cache-root', str(self.cache), *argv])
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(io.StringIO()):
            code = tooling_telemetry_cli.run(args)
        return code, json.loads(out.getvalue())

    def test_reports_span_counts_and_writes_nothing_and_opens_no_socket(self):
        before = self.snapshot()
        import socket
        with patch.object(socket.socket, 'connect', side_effect=AssertionError('socket')) as connect, \
                patch.object(socket, 'create_connection', side_effect=AssertionError('socket')) as dial:
            code, out = self.run_cli()
        self.assertEqual((code, out['status']), (0, 'ok'))
        self.assertIs(out['executionAuthorization'], False)
        spans = out['spans']
        self.assertEqual((spans['status'], spans['files'], spans['pendingExportFiles'], spans['droppedAttributes']),
                         ('ok', 2, 2, 2))
        self.assertIn('spans-pending-export', out['alerts'])
        self.assertTrue(any('trace derive' in item for item in out['cannotSee']))
        self.assertEqual(self.snapshot(), before)  # no retention pass, no lock, no journal
        self.assertEqual((connect.call_count, dial.call_count), (0, 0))

    def test_retention_control_the_old_route_would_write(self):
        """Mutation control: the pre-T009 read (Store().report()) deletes the expired cell."""
        before = self.snapshot()
        self.telemetry.Store().report()
        self.assertNotEqual(self.snapshot(), before)

    def test_expired_rows_are_left_out_not_deleted(self):
        report = audit.read_store_report()
        cutoff = (self.telemetry.today() - datetime.timedelta(days=audit.RETENTION_DAYS - 1)).isoformat()
        self.assertTrue(report['rows'])
        self.assertTrue(all(row['day'] >= cutoff for row in report['rows']))

    def test_unusable_span_store_is_reported_unavailable(self):
        root = self.spans_mod.default_directory()
        (root / 'notes.txt').write_text('x')
        code, out = self.run_cli()
        self.assertEqual((code, out['spans']['status'], out['spans']['reason']), (0, 'unavailable', 'store-unsafe'))
        self.assertIs(out['executionAuthorization'], False)

    def test_span_store_os_error_is_a_span_section_reason_not_a_log_refusal(self):
        from agent_braid import harness_otel_store
        with patch.object(harness_otel_store.SpanStore, 'summary', side_effect=OSError('private /path')):
            code, out = self.run_cli()
        self.assertEqual((code, out['status'], out['spans']['status'], out['spans']['reason']),
                         (0, 'ok', 'unavailable', 'store-unavailable'))
        self.assertNotIn('private', json.dumps(out))

    def test_foreign_or_corrupt_store_is_unavailable_and_untouched(self):
        db = self.telemetry.default_directory() / 'metrics.sqlite3'
        for content in (b'not a database' * 100, None):
            with self.subTest(garbage=content is not None):
                if content is None:
                    import sqlite3
                    db.unlink()
                    con = sqlite3.connect(db)
                    con.execute('PRAGMA application_id=7')
                    con.execute('CREATE TABLE t (x)')
                    con.commit()
                    con.close()
                else:
                    db.write_bytes(content)
                os.chmod(db, 0o600)
                before = self.snapshot()
                with self.assertRaises(ValueError):
                    audit.read_store_report()
                code, out = self.run_cli()
                self.assertEqual((code, out['reconciliation']['status']), (0, 'unavailable'))
                self.assertIs(out['executionAuthorization'], False)
                self.assertEqual(self.snapshot(), before)  # no -journal, -wal or -shm created

    def test_exported_counts_and_text_render(self):
        from agent_braid import harness_otel_store
        root = harness_otel_store.default_directory()
        span = sorted(root.glob('*' + harness_otel_store.SPAN_SUFFIX))[0]
        marker = root / (span.name[:-len(harness_otel_store.SPAN_SUFFIX)] + harness_otel_store.EXPORTED_SUFFIX)
        marker.touch(mode=0o600)
        code, out = self.run_cli()
        self.assertEqual((out['spans']['exportedFiles'], out['spans']['pendingExportFiles']), (1, 1))
        text = audit.render_text(out)
        self.assertIn('1 pending export, 1 exported', text)
        unavailable = dict(out, spans={'status': 'unavailable', 'reason': 'store-unsafe',
                                       'mode': 'derivation-command-only'})
        self.assertIn('Spans: unavailable (store-unsafe)', audit.render_text(unavailable))

    def test_unavailable_section_carries_no_counts(self):
        (self.spans_mod.default_directory() / 'notes.txt').write_text('x')
        section = audit.span_section()
        self.assertEqual(set(section), {'status', 'reason', 'mode'})

    def test_refusals_are_structured(self):
        with patch.object(audit, 'audit', side_effect=OSError('private /path')):
            code, out = self.run_cli()
        self.assertEqual((code, out['status'], out['reason']), (2, 'refused', 'logs-unreadable'))
        self.assertIs(out['executionAuthorization'], False)
        self.assertNotIn('private', json.dumps(out))


if __name__ == '__main__':
    unittest.main()
