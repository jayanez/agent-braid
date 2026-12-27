# SPDX-License-Identifier: AGPL-3.0-only
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import tempfile
import unittest

from scripts.build_native_plugin import VERSION

ROOT = Path(__file__).resolve().parents[1]
TAG = f'agent-braid--v{VERSION}'


class InstallerCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.log = self.base / 'calls'
        self.env = dict(os.environ, PATH=str(self.base) + ':/usr/bin:/bin', PLUGIN_TEST_LOG=str(self.log))
        self.platform('Darwin', 'arm64')

    def script(self, name, body):
        path = self.base / name
        path.write_text('#!/bin/sh\n' + body)
        path.chmod(0o755)

    def platform(self, system, machine, release='1', glibc=''):
        self.script('uname', f'case "$1" in -s) echo "{system}" ;; -m) echo "{machine}" ;; -r) echo "{release}" ;; esac\n')
        self.script('getconf', f'echo "glibc {glibc}"\n' if glibc else 'exit 1\n')

    def host(self, name, version='2.1.311 (Claude Code)', marketplaces='[]', plugins='[]', refuses_install=False):
        # Read-only questions are answered, not logged; the log holds what could change a host.
        self.script(name, 'case "$*" in\n'
                    f"  --version) echo '{version}'; exit ;;\n"
                    f"  'plugin marketplace list --json') echo '{marketplaces}'; exit ;;\n"
                    f"  'plugin list --json') echo '{plugins}'; exit ;;\n"
                    'esac\n'
                    'cat > /dev/null\n'  # a host that reads stdin must not eat a piped installer
                    f'printf "%s\\n" "{name} $*" >> "$PLUGIN_TEST_LOG"\n'
                    + ('case "$*" in "plugin install "*) exit 1 ;; esac\n' if refuses_install else ''))

    def run_installer(self, *args):
        return subprocess.run(['/bin/sh', str(ROOT / 'install.sh'), *args], env=self.env,
                              capture_output=True, text=True, stdin=subprocess.DEVNULL)


class PluginInstallerTests(InstallerCase):
    def test_a_program_of_the_current_directory_never_starts(self):
        self.host('claude')
        planted, marker = self.base / 'clone', self.base / 'ran'
        planted.mkdir()
        for name in ('uname', 'getconf', 'sed', 'awk', 'grep', 'claude', 'git'):
            (planted / name).write_text(f"#!/bin/sh\n: > '{marker}'\n")
            (planted / name).chmod(0o755)
        for value in ('.:{}', ':{}', '{}:', 'relative/..:{}'):
            with self.subTest(value):
                result = subprocess.run(['/bin/sh', str(ROOT / 'install.sh'), '--host', 'claude', '--dry-run'], cwd=planted,
                                        env=dict(self.env, PATH=value.format(self.env['PATH'])), capture_output=True, text=True)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertFalse(marker.exists())

    def test_no_host_refuses_without_installation(self):
        result = self.run_installer()
        self.assertEqual(result.returncode, 2)
        self.assertFalse(self.log.exists())

    def test_both_are_explicit_user_scoped_and_never_launch_a_session(self):
        self.host('codex'); self.host('claude')
        result = self.run_installer('--host', 'both', '--marketplace', '/a local catalog')
        self.assertEqual(result.returncode, 0, result.stderr)
        calls = self.log.read_text()
        self.assertIn('codex plugin marketplace add /a local catalog', calls)
        self.assertIn('codex plugin add agent-braid@agent-braid', calls)
        self.assertIn('claude plugin install agent-braid --marketplace /a local catalog --scope user', calls)
        self.assertNotIn(' exec ', calls)
        self.assertNotIn(' -p ', calls)

    def test_all_installs_every_host_found(self):
        self.host('codex'); self.host('claude')
        result = self.run_installer('--host', 'all', '--marketplace', '/catalog')
        self.assertEqual(result.returncode, 0, result.stderr)
        calls = self.log.read_text()
        self.assertIn('codex plugin add agent-braid@agent-braid', calls)
        self.assertIn('claude plugin install agent-braid --marketplace /catalog --scope user', calls)
        self.assertEqual(result.stderr, 'Agent Braid installer: OpenCode not found on PATH; skipping.\n')

    def test_all_skips_an_absent_host_with_a_notice(self):
        for present, absent, expected in [
                ('codex', 'Claude Code', ['codex plugin marketplace add', 'codex plugin add agent-braid@agent-braid']),
                ('claude', 'Codex', ['claude plugin install agent-braid'])]:
            with self.subTest(present=present):
                self.log.unlink(missing_ok=True)
                self.host(present)
                result = self.run_installer('--host', 'all')
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn(absent + ' not found on PATH; skipping', result.stderr)
                calls = self.log.read_text().splitlines()
                self.assertEqual(len(calls), len(expected))
                for call, prefix in zip(calls, expected):
                    self.assertTrue(call.startswith(prefix), call)
                (self.base / present).unlink()

    def test_all_dry_run_notices_the_skip_and_executes_nothing(self):
        self.host('codex')
        result = self.run_installer('--host', 'all', '--dry-run')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('Claude Code not found on PATH; skipping', result.stderr)
        self.assertFalse(self.log.exists())

    def test_all_refuses_when_no_host_is_found(self):
        result = self.run_installer('--host', 'all')
        self.assertEqual(result.returncode, 2)
        self.assertIn('No supported host found', result.stderr)
        self.assertFalse(self.log.exists())

    def test_both_is_a_deprecated_alias_for_codex_and_claude(self):
        self.host('codex'); self.host('claude')
        result = self.run_installer('--host', 'both')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('--host both is deprecated; use --host all', result.stderr)
        self.assertEqual(len(self.log.read_text().splitlines()), 3)

    def test_usage_lists_all_and_not_both_as_a_choice(self):
        result = self.run_installer('--help')
        self.assertEqual(result.returncode, 0)
        self.assertIn('[--host codex|claude|opencode|all]', result.stdout)
        self.assertIn('both is a deprecated alias for codex + claude only', result.stdout)
        self.assertIn('Select codex, claude, opencode or all', self.run_installer('--host', 'nope').stderr)

    def test_missing_second_host_is_checked_before_any_mutation(self):
        self.host('codex')
        result = self.run_installer('--host', 'both')
        self.assertEqual(result.returncode, 2)
        self.assertFalse(self.log.exists())

    def test_noninteractive_ambiguous_host_refuses_and_dry_run_does_not_execute(self):
        self.host('codex'); self.host('claude')
        self.assertEqual(self.run_installer().returncode, 2)
        result = self.run_installer('--host', 'both', '--dry-run')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(self.log.exists())

    def test_repeated_installs_use_the_same_native_selection(self):
        self.host('codex')
        for _ in range(2):
            self.assertEqual(self.run_installer('--host', 'codex').returncode, 0)
        lines = self.log.read_text().splitlines()
        self.assertEqual(lines[:2], lines[2:])

    def test_explicit_ref_is_independent_of_option_order(self):
        self.host('codex'); self.host('claude')
        for options in [('--ref', 'release', '--marketplace', '/catalog'),
                        ('--marketplace', '/catalog', '--ref', 'release')]:
            self.log.unlink(missing_ok=True)
            result = self.run_installer('--host', 'both', *options)
            self.assertEqual(result.returncode, 0, result.stderr)
            calls = self.log.read_text()
            self.assertIn('marketplace add /catalog --ref release', calls)
            self.assertIn('--marketplace /catalog#release --scope user', calls)

    def test_option_shaped_values_are_rejected_before_native_calls(self):
        self.host('codex')
        self.assertEqual(self.run_installer('--marketplace', '--help').returncode, 2)
        self.assertFalse(self.log.exists())


class PlatformAndVersionTests(InstallerCase):
    def test_unsupported_platforms_are_named_and_nothing_is_called(self):
        self.host('claude')
        for system, machine, glibc, shown in [
                ('Darwin', 'x86_64', '', 'Darwin x86_64'), ('Linux', 'aarch64', '2.39', 'Linux aarch64'),
                ('Linux', 'x86_64', '', 'Linux x86_64 without glibc'), ('Linux', 'x86_64', '2.17', 'with glibc 2.17'),
                ('MINGW64_NT-10.0', 'x86_64', '', 'MINGW64_NT-10.0 x86_64')]:
            for option in ([], ['--dry-run']):
                with self.subTest(shown=shown, option=option):
                    self.platform(system, machine, glibc=glibc)
                    result = self.run_installer('--host', 'claude', *option)
                    self.assertEqual(result.returncode, 2)
                    self.assertIn('Unsupported platform: ', result.stderr)
                    for text in (shown, 'Nothing was installed', 'Apple silicon', 'glibc 2.28', 'docs/tooling/INSTALL.md'):
                        self.assertIn(text, result.stderr)
                    self.assertFalse(self.log.exists())

    def test_supported_linux_installs_and_wsl_gets_a_notice(self):
        self.host('claude')
        for glibc, release, notice in [('2.28', '6.8.0-generic', False), ('2.39', '6.6.0-microsoft-standard-WSL2', True)]:
            with self.subTest(glibc=glibc):
                self.log.unlink(missing_ok=True)
                self.platform('Linux', 'x86_64', release, glibc)
                result = self.run_installer('--host', 'claude')
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual('has not been observed on WSL' in result.stderr, notice)
                self.assertTrue(self.log.exists())

    def test_old_or_unreadable_claude_code_is_refused_before_any_host_changes(self):
        self.host('codex')
        for version, expected in [('2.1.291 (Claude Code)', '2.1.291 is too old'), ('2.0.999', '2.0.999 is too old'),
                                  ('1.9.400', '1.9.400 is too old'), ('unknown', 'Could not read the Claude Code version')]:
            with self.subTest(version):
                self.host('claude', version)
                result = self.run_installer('--host', 'all')
                self.assertEqual(result.returncode, 2)
                self.assertIn(expected, result.stderr)
                self.assertFalse(self.log.exists())

    def test_the_minimum_and_later_claude_code_versions_are_accepted(self):
        for version in ('2.1.292 (Claude Code)', '2.1.1000', '2.2.0', '3.0.0'):
            with self.subTest(version):
                self.host('claude', version)
                self.assertEqual(self.run_installer('--host', 'claude', '--dry-run').returncode, 0)


class ClaudeUpdateTests(InstallerCase):
    KNOWN = '[{ "name": "agent-braid", "source": "git", "ref": "plugin-dist" }]'
    INSTALL = 'claude plugin install agent-braid --marketplace https://github.com/jayanez/agent-braid.git#'

    @staticmethod
    def installed(version):
        # As the host prints it: other plugins around, one of them at another scope.
        return ('[ { "id": "x@y", "version": "9", "scope": "user" },\n{ "id": "agent-braid@agent-braid", "version": "' + version
                + '",\n "scope": "user" }, { "id": "agent-braid@agent-braid", "version": "0.0.1", "scope": "project" } ]')

    def test_a_rerun_from_the_same_source_updates_and_prints_the_version(self):
        self.host('claude', marketplaces=self.KNOWN, plugins=self.installed(VERSION))
        result = self.run_installer('--host', 'claude')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.log.read_text().splitlines(), [
            self.INSTALL + 'plugin-dist --scope user', 'claude plugin marketplace update agent-braid',
            'claude plugin update agent-braid@agent-braid --scope user'])
        self.assertIn(f'Installed for Claude Code: agent-braid {VERSION}\n', result.stdout)

    def test_a_first_install_runs_no_update(self):
        self.host('claude', marketplaces='[{ "name": "agent-braid-other" }]')
        self.assertEqual(self.run_installer('--host', 'claude').returncode, 0)
        self.assertEqual(self.log.read_text().splitlines(), [self.INSTALL + 'plugin-dist --scope user'])

    def test_only_the_own_name_of_a_marketplace_counts_as_known(self):
        for listed, known in [
                ('[{ "name": "other", "owner": { "name": "agent-braid" } }]', False),
                ('[{ "name": "other", "plugins": [ { "name": "agent-braid" } ] }]', False),
                ('[{ "name": "other", "title": "agent-braid" }]', False),
                ('[{"source":{"name":"x"},"name":"agent-braid"}]', True)]:
            with self.subTest(listed):
                self.log.unlink(missing_ok=True)
                self.host('claude', marketplaces=listed)
                self.assertEqual(self.run_installer('--host', 'claude').returncode, 0)
                self.assertEqual(len(self.log.read_text().splitlines()), 3 if known else 1)

    def test_a_refused_source_prints_the_exact_remove_command_and_stops(self):
        self.host('claude', marketplaces=self.KNOWN, refuses_install=True)
        result = self.run_installer('--host', 'claude', '--ref', TAG)
        self.assertEqual(result.returncode, 2)
        self.assertIn('\n  claude plugin marketplace remove agent-braid\n'
                      f"  sh {ROOT / 'install.sh'} --host claude --ref {TAG}\n", result.stderr)
        self.assertIn('the installed plugin was not changed', result.stderr)
        self.assertEqual(self.log.read_text().splitlines(), [self.INSTALL + TAG + ' --scope user'])

    def test_the_rerun_line_gives_every_option_back_to_a_shell(self):
        self.host('claude', marketplaces=self.KNOWN, refuses_install=True)
        copy = self.base / "it's $(touch ran) here" / 'agent-braid-install.sh'
        copy.parent.mkdir()
        shutil.copyfile(ROOT / 'install.sh', copy)
        options = ['--host', 'claude', '--marketplace', "https://example.test/a b'$HOME;*#", '--ref', 'x y']
        piped = 'curl -fsSL https://raw.githubusercontent.com/jayanez/agent-braid/develop/install.sh | '
        for command, source, start in ((['/bin/sh', str(copy)], None, ['sh', str(copy)]),
                                       (['/bin/sh', '-s', '--'], copy.read_text(), ['sh', '-s', '--'])):
            with self.subTest(start=start):
                result = subprocess.run([*command, *options], env=self.env, capture_output=True, text=True, input=source or '')
                self.assertEqual(result.returncode, 2)
                lines = result.stderr.splitlines()
                line = lines[lines.index('  claude plugin marketplace remove agent-braid') + 1].strip()
                self.assertEqual(line.startswith(piped), source is not None)
                self.assertEqual(shlex.split(line.removeprefix(piped)), start + options)
        # zsh reads `=ls` as the path of `ls`.
        self.assertIn(" '=ls'", self.run_installer('--host', 'claude', '--ref', '=ls').stderr)

    def test_a_pinned_release_must_be_the_version_the_host_reports(self):
        for version, code in ((VERSION, 0), ('0.1.0-alpha.9', 2)):
            with self.subTest(version):
                self.host('claude', plugins=self.installed(version))
                result = self.run_installer('--host', 'claude', '--ref', TAG)
                self.assertEqual(result.returncode, code, result.stderr)
                self.assertEqual('not the requested' in result.stderr, code == 2)

    def test_the_version_is_read_from_any_layout_of_the_plugin_entry(self):
        for layout in (
                '[{"scope":"user","version":"%s","id":"agent-braid@agent-braid"}]',
                '[{ "id": "agent-braid@agent-braid", "enabled": true, "version": "%s", "scope": "user" }]',
                # The fields of the recorded SPEC-046 host output, plus an escaped quote before the version.
                '[{ "id": "agent-braid@agent-braid", "note": "a \\" } b", "mcpServers": { "agent-braid": { "version": "7", '
                '"args": [ "plugin", "serve" ] } }, "version": "%s", "scope": "user", "projectEnabled": false }]',
                '[{ "id": "agent-braid@agent-braid", "version": "0.0.1", "scope": "project" }, '
                '{ "version": "%s", "id": "agent-braid@agent-braid", "scope": "user" }]'):
            for version, code in ((VERSION, 0), ('0.1.0-alpha.9', 2)):
                with self.subTest(layout=layout, version=version):
                    self.host('claude', plugins=layout % version)
                    result = self.run_installer('--host', 'claude', '--ref', TAG)
                    self.assertEqual(result.returncode, code, result.stderr)
                    self.assertEqual(f'plugin version {version}, not the requested' in result.stderr, code == 2)
                    self.assertEqual('Installed for Claude Code: agent-braid ' + version in result.stdout, code == 0)

    def test_a_pinned_release_that_cannot_be_confirmed_fails(self):
        entry = '{ "id": "agent-braid@agent-braid", "version": "' + VERSION + '", "scope": "%s" }'
        for listed in ('[]', '', 'not json', '[' + entry % 'project' + ']', '[' + entry % 'user',
                       '[{ "id": "agent-braid@agent-braid", "scope": "user" }]',
                       '[{ "id": "x@y", "scope": "user", "nested": ' + entry % 'user' + ' }]'):
            with self.subTest(listed):
                self.host('claude', plugins=listed)
                result = self.run_installer('--host', 'claude', '--ref', TAG)
                self.assertEqual(result.returncode, 2)
                self.assertIn('Could not confirm the installed version', result.stderr)
                self.assertNotIn('Installed for Claude Code', result.stdout)
                # Without a pinned release nothing is claimed and nothing fails.
                result = self.run_installer('--host', 'claude')
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertNotIn('Installed for Claude Code', result.stdout)

    def test_a_piped_installer_is_not_consumed_by_a_host_that_reads_stdin(self):
        self.host('claude', marketplaces=self.KNOWN)
        result = subprocess.run(['/bin/sh', '-s', '--', '--host', 'claude'], env=self.env, capture_output=True,
                                text=True, input=(ROOT / 'install.sh').read_text())
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(len(self.log.read_text().splitlines()), 3)
        self.assertIn('No provider session was started', result.stdout)

    def test_a_download_that_was_cut_in_the_pipe_does_nothing(self):
        text = (ROOT / 'install.sh').read_text()
        self.host('claude')
        last = text.rindex('\n', 0, -1) + 1
        self.assertEqual(text[last:], '{ main "$@"; }\n')
        lines = [match.end() for match in re.finditer('\n', text[:last])]
        for end in [*lines[::5], *range(last, len(text) - 2)]:
            with self.subTest(end=end):
                result = subprocess.run(['/bin/sh', '-s', '--', '--host', 'claude'], env=self.env, capture_output=True,
                                        text=True, input=text[:end])
                self.assertEqual(result.stdout, '')
                self.assertFalse(self.log.exists())


class OpenCodeInstallerTests(InstallerCase):
    SOURCE = 'github:jayanez/agent-braid#plugin-dist::path:plugins/agent-braid'

    def test_opencode_runs_one_native_plugin_add_with_the_default_ref(self):
        self.host('opencode')
        result = self.run_installer('--host', 'opencode')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.log.read_text().splitlines(), ['opencode plugin add ' + self.SOURCE])
        self.assertNotIn('not found', result.stderr)

    def test_opencode_ref_applies_with_default_and_explicit_marketplace(self):
        self.host('opencode')
        for options in [('--ref', 'agent-braid--v0.1.0-alpha.7',), ('--ref', 'agent-braid--v0.1.0-alpha.7', '--marketplace',
                                                                      'https://github.com/jayanez/agent-braid.git')]:
            self.log.unlink(missing_ok=True)
            self.assertEqual(self.run_installer('--host', 'opencode', *options).returncode, 0)
            self.assertEqual(self.log.read_text().strip(), 'opencode plugin add '
                             'github:jayanez/agent-braid#agent-braid--v0.1.0-alpha.7::path:plugins/agent-braid')

    def test_opencode_custom_marketplace_without_ref_has_no_ref(self):
        self.host('opencode')
        for marketplace, expected in [('/a catalog', 'git+file:///a catalog'),
                                      ('https://github.com/acme/fork', 'github:acme/fork'),
                                      ('https://example.test/x.git', 'git+https://example.test/x.git')]:
            self.log.unlink(missing_ok=True)
            self.assertEqual(self.run_installer('--host', 'opencode', '--marketplace', marketplace).returncode, 0)
            self.assertEqual(self.log.read_text().strip(), 'opencode plugin add ' + expected + '::path:plugins/agent-braid')

    def test_opencode_refuses_when_absent_without_any_call(self):
        self.host('codex'); self.host('claude')
        result = self.run_installer('--host', 'opencode')
        self.assertEqual(result.returncode, 2)
        self.assertIn('OpenCode is unavailable', result.stderr)
        self.assertFalse(self.log.exists())

    def test_opencode_dry_run_executes_nothing(self):
        self.host('opencode')
        result = self.run_installer('--host', 'opencode', '--dry-run')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('<opencode> <plugin> <add> <' + self.SOURCE + '>', result.stdout)
        self.assertFalse(self.log.exists())

    def test_all_adds_opencode_when_found_and_keeps_the_other_commands(self):
        self.host('codex'); self.host('claude'); self.host('opencode')
        result = self.run_installer('--host', 'all', '--marketplace', '/catalog')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.log.read_text().splitlines(), [
            'codex plugin marketplace add /catalog',
            'codex plugin add agent-braid@agent-braid',
            'claude plugin install agent-braid --marketplace /catalog --scope user',
            'opencode plugin add git+file:///catalog::path:plugins/agent-braid'])
        self.assertEqual(result.stderr, '')

    def test_all_skips_absent_opencode_with_a_notice(self):
        self.host('codex')
        result = self.run_installer('--host', 'all')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('OpenCode not found on PATH; skipping', result.stderr)
        self.assertFalse(any(line.startswith('opencode') for line in self.log.read_text().splitlines()))

    def test_all_with_only_opencode_installs_it_and_skips_the_others(self):
        self.host('opencode')
        result = self.run_installer('--host', 'all')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.log.read_text().splitlines(), ['opencode plugin add ' + self.SOURCE])
        self.assertIn('Codex not found on PATH; skipping', result.stderr)
        self.assertIn('Claude Code not found on PATH; skipping', result.stderr)

    def test_both_never_touches_opencode(self):
        self.host('codex'); self.host('claude'); self.host('opencode')
        self.assertEqual(self.run_installer('--host', 'both').returncode, 0)
        calls = self.log.read_text().splitlines()
        self.assertEqual(len(calls), 3)
        self.assertFalse(any(call.startswith('opencode') for call in calls))

    def test_auto_selects_a_lone_opencode_and_ignores_it_next_to_codex(self):
        self.host('opencode')
        self.assertEqual(self.run_installer().returncode, 0)
        self.assertEqual(self.log.read_text().strip(), 'opencode plugin add ' + self.SOURCE)
        self.log.unlink()
        self.host('codex')
        self.assertEqual(self.run_installer().returncode, 0)
        self.assertFalse(any(line.startswith('opencode') for line in self.log.read_text().splitlines()))
        self.assertEqual(self.log.read_text().splitlines()[0], 'codex plugin marketplace add '
                         'https://github.com/jayanez/agent-braid.git --ref plugin-dist')

    def test_failed_native_manager_is_reported_and_nothing_else_is_invoked(self):
        path = self.base / 'opencode'
        path.write_text('#!/bin/sh\nexit 1\n')
        path.chmod(0o755)
        result = self.run_installer('--host', 'opencode')
        self.assertEqual(result.returncode, 2)
        self.assertIn('Native manager failed', result.stderr)
        self.assertFalse(self.log.exists())
