# SPDX-License-Identifier: AGPL-3.0-only
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest

from agent_braid import plugin_opencode
from agent_braid.plugin_package import inventory, verify_package
from scripts.build_native_plugin import VERSION

ROOT = Path(__file__).resolve().parents[1]
TAG = f'agent-braid--v{VERSION}'


# Codex and OpenCode as their public sources describe them (codex 0.177.4, opencode 2.1.4), as far as the installer uses them.
# A call that could change a host goes to the log. STUB_FAIL and STUB_KILL name a call that fails, or that ends the installer.
STUB = r'''
import hashlib, json, os, shutil, signal, sys
from pathlib import Path
name, args = sys.argv[1], sys.argv[2:]
line, base = ' '.join(args), Path(__file__).parent
package = Path(os.environ.get('STUB_PACKAGE') or base / 'package')
sys.stdin.read()
if line == '--version':
    print(os.environ.get('STUB_VERSION') or {'codex': 'codex-cli 0.177.4', 'opencode': '2.1.4'}[name])
    sys.exit()
reads = ('plugin marketplace list', 'plugin list')
if not line.startswith(reads):
    with open(os.environ['PLUGIN_TEST_LOG'], 'a') as log:
        print(name, line, file=log)
for variable in ('STUB_FAIL', 'STUB_KILL'):
    if os.environ.get(variable) and line.startswith(os.environ[variable]):
        if variable == 'STUB_KILL':
            os.kill(os.getppid(), signal.SIGTERM)
        sys.exit(1)
# The real OpenCode 2.6.7 says this until its background service, which the command starts, has loaded the plugins.
late = base / 'late'
if line.startswith('plugin update') and late.exists() and int(late.read_text()):
    late.write_text(str(int(late.read_text()) - 1))
    sys.exit('Error: Plugin is not configured: ' + args[2])
def copy(source, target):
    shutil.rmtree(target, ignore_errors=True)
    shutil.copytree(source, target)
if name == 'codex':
    home = Path(os.environ['CODEX_HOME'])
    state, snapshot = home / 'state.json', home / '.tmp/marketplaces/agent-braid'
    config = json.loads(state.read_text()) if state.exists() else {}
    if args[:3] == ['plugin', 'marketplace', 'list']:
        rows = [{'name': 'openai-curated', 'root': '/x'}]
        if 'source' in config:
            rows.append({'name': 'agent-braid', 'root': str(snapshot), 'marketplaceSource': {'sourceType': 'git', 'source': 'x'}})
        print(json.dumps({'marketplaces': rows}, indent=2))
    elif args[:3] == ['plugin', 'marketplace', 'add']:
        if config.setdefault('source', args[3:]) != args[3:]:
            sys.exit("marketplace 'agent-braid' is already added from a different source; remove it before adding this source")
        if not snapshot.exists():
            copy(package, snapshot)
    elif args[:3] == ['plugin', 'marketplace', 'upgrade']:
        copy(package, snapshot)
    elif args[:3] == ['plugin', 'marketplace', 'remove']:
        del config['source']
        shutil.rmtree(snapshot)
    elif args[:2] == ['plugin', 'add']:
        config['version'] = json.loads((snapshot / 'package-inventory.json').read_text())['version']
        cache = home / 'plugins/cache/agent-braid/agent-braid'
        shutil.rmtree(cache, ignore_errors=True)
        copy(snapshot, cache / config['version'])
    elif args[:2] == ['plugin', 'remove']:
        # It needs no marketplace, and what is not there is no error.
        config.pop('version', None)
        shutil.rmtree(home / 'plugins/cache/agent-braid/agent-braid', ignore_errors=True)
    elif args[:2] == ['plugin', 'list']:
        rows = [{'pluginId': 'agent-braid@agent-braid', 'version': config['version'], 'source': {'path': '/x'}}] if {'version', 'source'} <= set(config) else []
        print(json.dumps({'installed': rows, 'available': []}, indent=2))
    home.mkdir(parents=True, exist_ok=True)
    state.write_text(json.dumps(config))
else:
    source = args[2]
    config = Path(os.environ['HOME']) / '.config/opencode/opencode.json'
    value = json.loads(config.read_text()) if config.exists() else {}
    plugins = value.setdefault('plugins', [])
    cache = Path(os.environ['HOME']) / '.cache/opencode/npm' / ('git-agent-braid-' + hashlib.sha256(source.encode()).hexdigest()[:12])
    times = sorted(int(path.name) for path in cache.glob('*'))
    if args[1] == 'update':
        assert Path.cwd().resolve() == config.parent.resolve()
    if args[1] == 'remove':
        plugins[:] = [entry for entry in plugins if entry != source]
    elif args[1] == 'update' or not times:
        # An update to the revision that is there keeps the old copy, whatever its files are.
        revision = (package / 'package-inventory.json').read_text()
        if not times or (cache / str(times[-1]) / 'revision').read_text() != revision:
            generation = cache / str((times or [98])[-1] + 1)
            copy(package, generation / 'node_modules/agent-braid')
            (generation / 'revision').write_text(revision)
    if args[1] == 'add' and source not in plugins:
        plugins.append(source)
    config.parent.mkdir(parents=True, exist_ok=True)
    config.write_text(json.dumps(value))
'''
# Git without a network: the package of the test is what every URL has.
GIT_STUB = '''case "$1" in
  ls-remote) [ -d "$2/.git" ]; exit ;;
  init) mkdir -p "$3"; exit ;;
  fetch) echo "$*" >> "$PLUGIN_TEST_LOG.git"; [ -z "${STUB_GIT_FAIL-}" ]; exit ;;
  checkout) mkdir plugins && cp -Rp "${PLUGIN_TEST_LOG%calls}package" plugins/agent-braid ;;
esac
'''


class InstallerCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.log = self.base / 'calls'
        self.home = self.base / 'a home'
        self.home.mkdir()
        self.env = dict(os.environ, PATH=str(self.base) + ':/usr/bin:/bin', PLUGIN_TEST_LOG=str(self.log), HOME=str(self.home),
                        CODEX_HOME=str(self.home / '.codex'))
        self.installer = ROOT / 'install.sh'
        for name in ('XDG_CACHE_HOME', 'XDG_CONFIG_HOME', 'OPENCODE_CONFIG_DIR', 'OPENCODE_CONFIG', 'OPENCODE_CONFIG_CONTENT'):
            self.env.pop(name, None)
        self.platform('Darwin', 'arm64')
        self.script('git', GIT_STUB)
        (self.base / 'stub.py').write_text(STUB)
        self.package(self.base / 'package')

    @staticmethod
    def package(root, version=VERSION, text='one'):
        """A small package in the layout of the builder."""
        shutil.rmtree(root, ignore_errors=True)
        (root / 'a directory').mkdir(parents=True)
        (root / 'launch').write_text('#!/bin/sh\nexit 9\n')
        (root / 'launch').chmod(0o755)
        (root / 'package.json').write_text('{}\n')
        (root / 'a directory/a file.txt').write_text(text)
        value = {'schema': 'agent-braid-plugin-package/v1', 'version': version, 'files': inventory(root)}
        (root / 'package-inventory.json').write_text(json.dumps(value, sort_keys=True, indent=2) + '\n')
        verify_package(root)

    def calls(self):
        """What was asked of the hosts since the last time."""
        lines = self.log.read_text().splitlines() if self.log.exists() else []
        self.log.unlink(missing_ok=True)
        return lines

    def script(self, name, body):
        path = self.base / name
        path.write_text('#!/bin/sh\n' + body)
        path.chmod(0o755)

    def platform(self, system, machine, release='1', glibc=''):
        self.script('uname', f'case "$1" in -s) echo "{system}" ;; -m) echo "{machine}" ;; -r) echo "{release}" ;; esac\n')
        self.script('getconf', f'echo "glibc {glibc}"\n' if glibc else 'exit 1\n')

    def host(self, name, version='2.1.311 (Claude Code)', marketplaces='[]', plugins='[]', refuses_install=False):
        if name != 'claude':
            self.script(name, f'exec {shlex.quote(sys.executable)} {shlex.quote(str(self.base / "stub.py"))} {name} "$@"\n')
            return
        # Read-only questions are answered, not logged; the log holds what could change a host.
        self.script(name, 'case "$*" in\n'
                    f"  --version) echo '{version}'; exit ;;\n"
                    f"  'plugin marketplace list --json') echo '{marketplaces}'; exit ;;\n"
                    f"  'plugin list --json') echo '{plugins}'; exit ;;\n"
                    'esac\n'
                    'cat > /dev/null\n'  # a host that reads stdin must not eat a piped installer
                    f'printf "%s\\n" "{name} $*" >> "$PLUGIN_TEST_LOG"\n'
                    + ('case "$*" in "plugin install "*) exit 1 ;; esac\n' if refuses_install else ''))

    def catalog(self, name, git=True):
        """A marketplace directory, as the host names it."""
        root = self.base.resolve() / name
        self.package(root / 'plugins/agent-braid')
        if git:
            (root / '.git').mkdir()
        return str(root)

    def run_installer(self, *args, shell='/bin/sh'):
        return subprocess.run([shell, str(self.installer), *args], env=self.env,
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
        catalog = self.catalog('a local catalog')
        result = self.run_installer('--host', 'both', '--marketplace', catalog)
        self.assertEqual(result.returncode, 0, result.stderr)
        calls = self.log.read_text()
        self.assertIn(f'codex plugin marketplace add {catalog}', calls)
        self.assertIn('codex plugin add agent-braid@agent-braid', calls)
        self.assertIn(f'claude plugin install agent-braid --marketplace {catalog} --scope user', calls)
        self.assertNotIn(' exec ', calls)
        self.assertNotIn(' -p ', calls)

    def test_all_installs_every_host_found(self):
        self.host('codex'); self.host('claude')
        catalog = self.catalog('catalog')
        result = self.run_installer('--host', 'all', '--marketplace', catalog)
        self.assertEqual(result.returncode, 0, result.stderr)
        calls = self.log.read_text()
        self.assertIn('codex plugin add agent-braid@agent-braid', calls)
        self.assertIn(f'claude plugin install agent-braid --marketplace {catalog} --scope user', calls)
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
        first = ['codex plugin marketplace add https://github.com/jayanez/agent-braid.git --ref plugin-dist',
                 'codex plugin add agent-braid@agent-braid']
        self.assertEqual(self.calls(), [*first, first[0], 'codex plugin marketplace upgrade agent-braid', first[1]])

    def test_explicit_ref_is_independent_of_option_order(self):
        self.host('codex'); self.host('claude')
        url = 'https://example.test/catalog'
        for options in [('--ref', 'release', '--marketplace', url), ('--marketplace', url, '--ref', 'release')]:
            self.log.unlink(missing_ok=True)
            result = self.run_installer('--host', 'both', *options)
            self.assertEqual(result.returncode, 0, result.stderr)
            calls = self.log.read_text()
            self.assertIn(f'marketplace add {url} --ref release', calls)
            self.assertIn(f'--marketplace {url}#release --scope user', calls)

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
                if end > text.index('\nset -eu\n'):  # only a cut in the comments at the top ends like an empty script
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn('the script is not complete', result.stderr)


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
        for options in [('--ref', TAG), ('--ref', TAG, '--marketplace', 'https://github.com/jayanez/agent-braid.git')]:
            self.log.unlink(missing_ok=True)
            self.assertEqual(self.run_installer('--host', 'opencode', *options).returncode, 0)
            self.assertEqual(self.log.read_text().strip(), 'opencode plugin add '
                             f'github:jayanez/agent-braid#{TAG}::path:plugins/agent-braid')

    def test_opencode_custom_marketplace_without_ref_has_no_ref(self):
        self.host('opencode')
        catalog = self.catalog('a catalog')
        for marketplace, expected in [(catalog, 'git+file://' + catalog), ('https://github.com/acme/fork', 'github:acme/fork'),
                                      ('acme/fork', 'github:acme/fork'),
                                      ('https://example.test/x.git', 'git+https://example.test/x.git')]:
            self.log.unlink(missing_ok=True)
            shutil.rmtree(self.home / '.config', ignore_errors=True)
            self.assertEqual(self.run_installer('--host', 'opencode', '--marketplace', marketplace).returncode, 0)
            self.assertEqual(self.log.read_text().strip(), 'opencode plugin add ' + expected + '#::path:plugins/agent-braid')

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
        catalog = self.catalog('catalog')
        result = self.run_installer('--host', 'all', '--marketplace', catalog)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.log.read_text().splitlines(), [
            f'codex plugin marketplace add {catalog}',
            'codex plugin add agent-braid@agent-braid',
            f'claude plugin install agent-braid --marketplace {catalog} --scope user',
            f'opencode plugin add git+file://{catalog}#::path:plugins/agent-braid'])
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
        result = self.run_installer()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('OpenCode is on PATH too and is not changed', result.stderr)
        self.assertFalse(any(line.startswith('opencode') for line in self.log.read_text().splitlines()))
        self.assertEqual(self.log.read_text().splitlines()[0], 'codex plugin marketplace add '
                         'https://github.com/jayanez/agent-braid.git --ref plugin-dist')

    def test_failed_native_manager_is_reported_and_nothing_else_is_invoked(self):
        self.host('opencode')
        self.env['STUB_FAIL'] = 'plugin add'
        result = self.run_installer('--host', 'opencode')
        self.assertEqual(result.returncode, 2)
        self.assertIn('Native manager failed', result.stderr)
        self.assertEqual(self.calls(), ['opencode plugin add ' + self.SOURCE])


class HostCase(InstallerCase):
    """Codex and OpenCode: install, update, change of source and removal."""
    URL = 'https://github.com/jayanez/agent-braid.git'
    SOURCE = OpenCodeInstallerTests.SOURCE
    PINNED = f'github:jayanez/agent-braid#{TAG}::path:plugins/agent-braid'

    def setUp(self):
        super().setUp()
        for name in ('codex', 'opencode'):
            self.host(name)
        self.config = self.home / '.config/opencode/opencode.json'

    def install(self, host, *args, code=0, shell='/bin/sh', **env):
        self.env.update(env)
        result = self.run_installer('--host', host, *args, shell=shell)
        for name in env:
            del self.env[name]
        self.assertEqual(result.returncode, code, result.stderr)
        # Whatever happened, nothing of the verification stays.
        self.assertFalse((self.home / '.cache/agent-braid').exists())
        return result

    def installed(self, host):
        """The text of the installed package; None if there is none."""
        if host == 'codex':
            found = list(self.home.glob('.codex/plugins/cache/agent-braid/agent-braid/*/a directory/a file.txt'))
        else:
            found = sorted(self.home.glob('.cache/opencode/npm/git-*/*/node_modules/agent-braid/a directory/a file.txt'),
                           key=lambda path: int(path.parents[3].name))
        return found[-1].read_text() if found else None

    def configure(self, value):
        self.config.parent.mkdir(parents=True, exist_ok=True)
        self.config.write_text(value if isinstance(value, str) else json.dumps(value))


class HostLifecycleTests(HostCase):
    def test_a_first_install_a_rerun_and_an_update(self):
        dash = '/bin/dash' if Path('/bin/dash').exists() else '/bin/sh'
        for host in ('codex', 'opencode'):
            with self.subTest(host):
                self.package(self.base / 'package')
                name = {'codex': 'Codex', 'opencode': 'OpenCode'}[host]
                result = self.install(host, shell=dash)
                self.assertIn(f'Installed for {name}: agent-braid {VERSION}\n', result.stdout)
                self.assertEqual(self.installed(host), 'one')
                first = self.calls()
                self.install(host)
                rerun = self.calls()
                self.package(self.base / 'package', '9.9.9', 'two')
                self.assertIn(f'Installed for {name}: agent-braid 9.9.9\n', self.install(host, shell=dash).stdout)
                self.assertEqual(self.installed(host), 'two')
                update = self.calls()
                if host == 'codex':
                    refresh = [first[0], 'codex plugin marketplace upgrade agent-braid', first[1]]
                    self.assertEqual((rerun, update), (refresh, refresh))
                else:
                    self.assertEqual((first, rerun), (['opencode plugin add ' + self.SOURCE],) * 2)
                    self.assertEqual(update, [*first, 'opencode plugin update ' + self.SOURCE])
                    self.assertEqual(json.loads(self.config.read_text()), {'plugins': [self.SOURCE]})

    def test_an_opencode_service_that_has_not_loaded_its_plugins_yet_is_asked_again(self):
        self.script('sleep', 'exit 0\n')
        self.install('opencode')
        self.package(self.base / 'package', '9.9.9', 'two')
        update = 'opencode plugin update ' + self.SOURCE
        (self.base / 'late').write_text('1000')  # never
        self.calls()
        result = self.install('opencode', code=2)
        self.assertIn('Plugin is not configured', result.stderr)
        self.assertIn('Native manager failed', result.stderr)
        self.assertEqual(self.calls()[1:], [update] * 60)
        (self.base / 'late').write_text('2')
        result = self.install('opencode')
        self.assertIn('Installed for OpenCode: agent-braid 9.9.9\n', result.stdout)
        self.assertNotIn('not configured', result.stderr)
        self.assertEqual(self.calls()[1:], [update] * 3)
        self.package(self.base / 'package', '9.9.10', 'three')
        self.install('opencode', code=2, STUB_FAIL='plugin update')  # another failure is not repeated
        self.assertEqual(self.calls()[1:], [update])

    def test_a_pinned_release_must_be_the_version_of_the_package_before_a_host_changes(self):
        for host in ('codex', 'opencode'):
            with self.subTest(host):
                result = self.install(host, '--ref', 'agent-braid--v0.0.1', code=2)
                self.assertIn(f'says that its version is {VERSION}', result.stderr)
                self.assertEqual(self.calls(), [])
                self.install(host, '--ref', TAG)
                self.assertTrue(self.calls())

    def test_another_source_is_refused_with_the_command_that_removes_it(self):
        for host, remove in (('codex', 'codex plugin marketplace remove agent-braid'),
                             ('opencode', f"opencode plugin remove '{self.SOURCE}'")):
            with self.subTest(host):
                self.install(host)
                self.calls()
                result = self.install(host, '--ref', TAG, code=2)
                lines = result.stderr.splitlines()
                self.assertIn('  ' + remove, lines)
                self.assertIn(f"  sh {ROOT / 'install.sh'} --host {host} --ref {TAG}", lines)
                self.assertEqual(self.installed(host), 'one')
                calls = self.calls()
                self.assertFalse([call for call in calls if ' upgrade ' in call or 'plugin add agent' in call or 'opencode' in call])
                # The two lines, as the user gives them to a shell.
                subprocess.run(['/bin/sh', '-c', remove], env=self.env, check=True, stdin=subprocess.DEVNULL, capture_output=True)
                self.install(host, '--ref', TAG)
        self.assertEqual(json.loads(self.config.read_text()), {'plugins': [self.PINNED]})

    def test_a_package_that_is_not_whole_reaches_no_host(self):
        def edit(path, text):
            (self.base / 'package' / path).write_text(text)
        faults = {
            'a file is not the one': lambda: edit('a directory/a file.txt', 'two'),
            'other files than': lambda: edit('extra', ''),
            'other files are executable': lambda: (self.base / 'package/package.json').chmod(0o755),
            'it has no package-inventory.json': lambda: (self.base / 'package/package-inventory.json').unlink(),
            'cannot be read': lambda: edit('package-inventory.json', '{"files": {}}'),
            'it has other files': lambda: ((self.base / 'package/launch').unlink(), (self.base / 'package/launch').symlink_to('/bin/sh')),
        }
        for host in ('codex', 'all'):
            for reason, damage in faults.items():
                with self.subTest(host=host, reason=reason):
                    self.host('claude')
                    self.package(self.base / 'package')
                    damage()
                    self.assertIn(reason, self.install(host, code=2).stderr)
                    self.assertEqual(self.calls(), [])
        self.assertIn('Could not download the package', self.install('codex', code=2, STUB_GIT_FAIL='1').stderr)
        self.assertEqual(self.calls(), [])

    def test_a_host_that_installs_something_else_is_not_reported_as_installed(self):
        self.package(self.base / 'other', text='other')
        for host in ('codex', 'opencode'):
            with self.subTest(host):
                result = self.install(host, code=2, STUB_PACKAGE=str(self.base / 'other'))
                self.assertIn('not the package that was verified', result.stderr)
                self.assertNotIn('Installed for', result.stdout)
                self.install(host, *(['--ref', 'plugin-dist']))

    def test_an_interrupted_run_leaves_the_old_installation_and_a_rerun_completes(self):
        for host, steps in (('codex', ('plugin marketplace add', 'plugin marketplace upgrade', 'plugin add')),
                            ('opencode', ('plugin add', 'plugin update'))):
            self.package(self.base / 'package')
            self.install(host)
            for number, step in enumerate(steps):
                for variable, code in (('STUB_FAIL', 2), ('STUB_KILL', 143)):
                    with self.subTest(host=host, step=step, variable=variable):
                        before, text = self.installed(host), f'{number}{variable}'
                        self.package(self.base / 'package', '9.9.9', text)
                        self.assertNotIn('Installed for', self.install(host, code=code, **{variable: step}).stdout)
                        self.assertEqual(self.installed(host), before)
                        self.install(host)
                        self.assertEqual(self.installed(host), text)

    def test_a_codex_refresh_that_fails_names_the_way_without_a_time_limit(self):
        self.install('codex')
        self.package(self.base / 'package', '9.9.9', 'two')
        lines = self.install('codex', code=2, STUB_FAIL='plugin marketplace upgrade').stderr.splitlines()
        remove = 'codex plugin marketplace remove agent-braid'
        self.assertIn('30 seconds', ' '.join(lines))
        self.assertEqual(lines[lines.index('  ' + remove) + 1], f"  sh {ROOT / 'install.sh'} --host codex")
        subprocess.run(['/bin/sh', '-c', remove], env=self.env, check=True, stdin=subprocess.DEVNULL, capture_output=True)
        self.assertEqual(self.installed('codex'), 'one')
        self.calls()
        self.install('codex', STUB_FAIL='plugin marketplace upgrade')
        self.assertEqual(self.installed('codex'), 'two')

    def test_a_changed_opencode_cache_is_named_and_the_printed_command_corrects_it(self):
        self.install('opencode')
        package = next(self.home.glob('.cache/opencode/npm/git-*/*/node_modules/agent-braid'))
        (package / '.DS_Store').write_text('')
        for _ in range(2):
            lines = self.install('opencode', code=2).stderr.splitlines()
            self.assertIn(f"  rm -r '{package.parents[2]}'", lines)
        subprocess.run(['/bin/sh', '-c', lines[lines.index(f"  rm -r '{package.parents[2]}'")]], check=True)
        self.install('opencode')
        self.assertEqual(self.installed('opencode'), 'one')

    def test_a_first_install_that_was_interrupted_completes_on_a_rerun(self):
        for host in ('codex', 'opencode'):
            with self.subTest(host):
                self.install(host, code=143, STUB_KILL='plugin add')
                self.assertIsNone(self.installed(host))
                self.install(host)
                self.assertEqual(self.installed(host), 'one')

    def test_old_unreadable_and_missing_hosts_are_refused_before_any_call(self):
        for host, name, old in (('codex', 'Codex', 'codex-cli 0.163.9'), ('opencode', 'OpenCode', '2.1.3')):
            with self.subTest(host):
                self.assertIn('is too old', self.install(host, code=2, STUB_VERSION=old).stderr)
                self.assertIn(f'Could not read the {name} version', self.install(host, code=2, STUB_VERSION='unknown').stderr)
                (self.base / host).unlink()
                self.assertIn(f'{name} is unavailable', self.install(host, code=2).stderr)
                self.assertEqual(self.calls(), [])

    def test_sources_that_a_host_cannot_use_are_refused_before_any_call(self):
        plain = self.catalog('plain catalog', git=False)
        for host, options, reason in (
                ('opencode', ('--marketplace', plain), 'is not a Git repository'),
                ('all', ('--marketplace', plain), 'is not a Git repository'),
                ('codex', ('--marketplace', plain, '--ref', 'x'), 'only with a Git URL'),
                ('codex', ('--marketplace', str(self.base / 'nothing')), 'There is no directory'),
                ('codex', ('--marketplace', self.URL + '#x'), 'Give the ref with --ref'),
                ('codex', ('--marketplace', 'name'), 'is not a URL')):
            with self.subTest(host=host, options=options):
                self.assertIn(reason, self.install(host, *options, code=2).stderr)
                self.assertEqual(self.calls(), [])
        self.install('codex', '--marketplace', plain)
        self.install('codex', '--marketplace', plain)
        # Codex reads a directory in place and refuses to refresh it.
        self.assertFalse([call for call in self.calls() if 'upgrade' in call])

    def test_nothing_is_written_outside_the_directories_of_the_hosts(self):
        self.install('all')
        self.assertEqual(sorted(path.name for path in self.home.iterdir()), ['.cache', '.codex', '.config'])
        self.assertEqual([path.name for path in (self.home / '.cache').iterdir()], ['opencode'])
        self.assertEqual([path.name for path in (self.home / '.config').iterdir()], ['opencode'])

    def test_no_consent_is_given_and_nothing_of_the_package_starts(self):
        # `launch` of the test package ends with status 9.
        result = self.install('all')
        self.assertIn('Next: open Agent Braid setup', result.stdout)
        self.assertFalse([call for call in self.calls() if re.search('setup|telemetry|consent|--yes', call)])

    def test_a_real_git_source_below_a_path_with_spaces(self):
        (self.base / 'git').unlink()
        root = Path(self.catalog('a real catalog', git=False))
        git = ['git', '-C', str(root), '-c', 'user.name=t', '-c', 'user.email=t@example.test', '-c', 'commit.gpgsign=false']
        subprocess.run(['git', 'init', '-q', str(root)], check=True)
        for command in (['add', '-A'], ['commit', '-qm', 'one'], ['tag', TAG]):
            subprocess.run([*git, *command], check=True)
        self.install('opencode', '--marketplace', str(root), '--ref', TAG)
        self.assertEqual(self.calls(), [f'opencode plugin add git+file://{root}#{TAG}::path:plugins/agent-braid'])
        self.install('opencode', '--marketplace', str(root), '--ref', TAG)
        self.assertIn('Could not download', self.install('codex', '--marketplace', str(root / 'missing').replace(str(root), 'file://' + str(root)),
                                                         code=2).stderr)

    def test_the_inventory_of_a_damaged_package_is_judged_as_the_product_judges_it(self):
        text = (self.base / 'package/package-inventory.json').read_text()
        for old, new in (('"launch"', '"../launch"'), ('"launch"', '"/launch"'), ('alpha', 'al pha'), ('/v1', '/v2'), ('}\n', '\n'),
                         ('"executable": true', '"executable": false')):
            with self.subTest(new=new):
                self.assertIn(old, text)
                (self.base / 'package/package-inventory.json').write_text(text.replace(old, new))
                if new != 'al pha':
                    with self.assertRaises(ValueError):
                        verify_package(self.base / 'package')
                self.install('codex', code=2)
                self.assertEqual(self.calls(), [])


class OpenCodeSourceTests(HostCase):
    def test_every_form_of_a_second_source_is_found(self):
        jsonc = self.config.with_suffix('.jsonc')
        other = 'github:jayanez/agent-braid#other::path:plugins/agent-braid'
        for path, value, remedy in (
                (self.config, {'plugins': ['x', other]}, f"opencode plugin remove '{other}'"),
                (self.config, {'plugins': [{'package': other}]}, f"opencode plugin remove '{other}'"),
                (self.config, {'plugins': [self.SOURCE, self.SOURCE]}, f"opencode plugin remove '{self.SOURCE}'"),
                (self.config, {'plugins': ['agent-braid@1']}, 'opencode plugin remove agent-braid@1'),
                (self.config, {'plugin': [[self.SOURCE, {}]]}, f"delete the entry '{self.SOURCE}'"),
                (jsonc, '// "a" {\n{ /* " */ "plugins": [ // x\n "' + other.replace('/', '\\/') + '", ], }', f"opencode plugin remove '{other}'"),
                (self.config, {'mcp': {'agent-braid': {'type': 'local'}}}, 'delete the MCP server "agent-braid"'),
                (self.config, {'mcp': {'servers': {'agent-braid': {}}}}, 'delete the MCP server "agent-braid"')):
            with self.subTest(value=value):
                self.config.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(value if isinstance(value, str) else json.dumps(value))
                before = path.read_bytes()
                self.assertIn('\n  ' + remedy, self.install('all', code=2).stderr)
                self.assertEqual((self.calls(), path.read_bytes()), ([], before))
            path.unlink()

    def test_the_selected_source_in_the_file_that_the_host_does_not_edit_is_a_second_one(self):
        self.configure({})
        self.config.with_suffix('.jsonc').write_text(json.dumps({'plugins': [self.SOURCE]}))
        self.assertIn('delete the entry', self.install('opencode', code=2).stderr)
        self.assertEqual(self.calls(), [])

    def test_skills_of_a_python_installation_are_refused(self):
        for directory in ('.claude/skills', '.agents/skills', '.config/opencode/skills', '.config/opencode/skill'):
            with self.subTest(directory):
                skill = self.home / directory / 'agent-braid-analyze/SKILL.md'
                skill.parent.mkdir(parents=True)
                skill.write_text('')
                self.assertIn(f"'{self.home / directory}'", self.install('opencode', code=2).stderr)
                self.assertEqual(self.calls(), [])
                shutil.rmtree(self.home / directory)

    def test_a_copy_in_a_plugin_directory_of_the_host_is_refused(self):
        for directory, name, link in (('plugin', 'agent-braid', False), ('plugins', 'agent-braid', False), ('plugins', 'agent-braid', True),
                                      ('plugins', 'another name', False), ('plugins', 'another name', True), ('plugin', 'agent-braid.ts', None)):
            with self.subTest(directory=directory, name=name, link=link):
                path = self.config.parent / directory / name
                path.parent.mkdir(parents=True)
                source = self.base / 'a copy' if link else path
                if link is None:
                    path.write_text('')
                else:
                    source.mkdir()
                    (source / 'package.json').write_text('{"exports": {"name": "x"}, "name": "agent-braid"}')
                if link:
                    path.symlink_to(source)
                for options in ((), ('--uninstall',)):
                    self.assertIn(f"  delete '{path}'", self.install('opencode', *options, code=2).stderr.splitlines())
                self.assertEqual(self.calls(), [])
                shutil.rmtree(path.parent)
                shutil.rmtree(self.base / 'a copy', ignore_errors=True)

    def test_other_plugins_in_a_plugin_directory_are_kept(self):
        for name, text in (('other', '{"name": "other", "x": {"name": "agent-braid"}}'), ('agent-braid-view', '{"name": "agent-braid-view"}'),
                           ('no package', None), ('damaged', '{')):
            path = self.config.parent / 'plugins' / name
            path.mkdir(parents=True)
            if text:
                (path / 'package.json').write_text(text)
        os.mkfifo(self.config.parent / 'plugins/no package/package.json')
        self.install('opencode')

    def test_a_configuration_that_is_a_pipe_is_refused_without_waiting(self):
        os.mkfifo(self.base / 'pipe')
        self.assertIn('cannot be read', self.install('opencode', code=2, OPENCODE_CONFIG=str(self.base / 'pipe')).stderr)

    def test_the_configuration_that_the_environment_names_is_read_too(self):
        other = 'github:jayanez/agent-braid#other::path:plugins/agent-braid'
        path = self.base / 'a file.jsonc'
        for value, remedy in (({'plugins': [other]}, f"delete the entry '{other}' from "),
                              ({'plugins': [self.SOURCE]}, f"delete the entry '{self.SOURCE}' from "),
                              ({'mcp': {'agent-braid': {}}}, 'delete the MCP server "agent-braid" from ')):
            path.write_text(json.dumps(value))
            for env, where in (({'OPENCODE_CONFIG': str(path)}, f"'{path}'"),
                               ({'OPENCODE_CONFIG_CONTENT': json.dumps(value)}, 'the variable OPENCODE_CONFIG_CONTENT')):
                with self.subTest(value=value, env=env):
                    self.assertIn(remedy + where, self.install('opencode', code=2, **env).stderr)
                    self.assertIn(remedy + where, self.install('opencode', '--uninstall', code=2, **env).stderr)
                    self.assertEqual(self.calls(), [])
        path.write_text('{')
        for env, reason in (({'OPENCODE_CONFIG': str(path)}, 'cannot be read'), ({'OPENCODE_CONFIG_CONTENT': '{'}, 'cannot be read'),
                            ({'OPENCODE_CONFIG': 'relative'}, 'must be absolute paths')):
            with self.subTest(env):
                self.assertIn(reason, self.install('opencode', code=2, **env).stderr)
                self.assertEqual(self.calls(), [])

    def test_an_environment_that_names_nothing_of_agent_braid_changes_nothing(self):
        self.install('opencode', OPENCODE_CONFIG='', OPENCODE_CONFIG_CONTENT='')
        self.install('opencode', OPENCODE_CONFIG=str(self.base / 'nothing'), OPENCODE_CONFIG_CONTENT='{"plugins": ["x"]}')
        # The file that is read anyway, also under another name, is no second source.
        (self.base / 'link').symlink_to(self.config)
        for path in (self.config, self.base / 'link'):
            self.install('opencode', OPENCODE_CONFIG=str(path))

    def test_a_second_source_of_the_system_is_refused(self):
        system = {'Darwin': '/Library/Application Support/opencode', 'Linux': '/etc/opencode'}
        text = self.installer.read_text()
        for name, path in system.items():
            self.assertEqual(text.count(path), 1)
            system[name] = self.base / f'system of {name}'
            text = text.replace(path, str(system[name]) if name == 'Darwin' else f"'{system[name]}'")
        self.installer = self.base / 'install.sh'
        self.installer.write_text(text)
        for name, machine, glibc in (('Darwin', 'arm64', ''), ('Linux', 'x86_64', '2.39')):
            self.platform(name, machine, glibc=glibc)
            for file, value, remedy in (
                    ('opencode.json', json.dumps({'plugins': [self.SOURCE]}), f"delete the entry '{self.SOURCE}'"),
                    ('opencode.jsonc', json.dumps({'mcp': {'agent-braid': {}}}), 'delete the MCP server "agent-braid"'),
                    ('skill/agent-braid-plan/SKILL.md', '', 'delete the skills'),
                    ('skills/agent-braid-plan/SKILL.md', '', 'delete the skills'),
                    ('plugin/agent-braid/index.js', '', 'delete '),
                    ('plugins/agent-braid/index.js', '', 'delete ')):
                with self.subTest(system=name, file=file):
                    path = system[name] / file
                    path.parent.mkdir(parents=True)
                    path.write_text(value)
                    result = self.install('opencode', code=2)
                    self.assertIn(remedy, result.stderr)
                    self.assertIn(f"'{system[name]}", result.stderr)
                    self.assertEqual((self.calls(), list(self.home.iterdir())), ([], []))
                    shutil.rmtree(system[name])

    def test_a_configuration_that_cannot_be_read_is_refused_and_an_unrelated_one_is_kept(self):
        for text in ('', '{', '[]', '{"a": "b}', '{} {}', '{"plugins": ["x"}', '{ /* '):
            with self.subTest(text):
                self.configure(text)
                self.assertIn('cannot be read', self.install('opencode', code=2).stderr)
                self.assertEqual((self.calls(), self.config.read_text()), ([], text))
        self.configure({'plugins': ['x'], 'mcp': {'other': {'command': ['agent-braid']}}, 'a': [1, True, None, -2.5e3, 'jayanez/agent-braid']})
        self.install('opencode')
        self.assertEqual(json.loads(self.config.read_text())['plugins'], ['x', self.SOURCE])

    def test_the_installer_and_the_doctor_name_the_same_sources(self):
        for source in ('agent-braid', 'agent-braid@1.0', 'agent-braid-other', 'x-agent-braid', 'github:jayanez/agent-braid',
                       'git+https://github.com/JAYANEZ/Agent-Braid.git#x', 'jayanez/agent-braid-view', '/a/plugins/agent-braid/',
                       'github:acme/fork#x::path:plugins/agent-braid', 'plugins/agent-braid', 'myplugins/agent-braid', 'other'):
            with self.subTest(source):
                self.configure({'plugins': [source]})
                result = self.run_installer('--host', 'opencode', '--dry-run')
                self.assertEqual(result.returncode == 2, plugin_opencode._is_plugin_source(source), result.stderr)

    def test_relative_host_directories_are_refused(self):
        for name in ('XDG_CONFIG_HOME', 'XDG_CACHE_HOME', 'OPENCODE_CONFIG_DIR'):
            with self.subTest(name):
                self.assertIn('must be absolute paths', self.install('opencode', code=2, **{name: 'relative'}).stderr)
                self.assertEqual(self.calls(), [])

    def test_a_relative_path_for_a_host_that_is_not_selected_is_no_reason(self):
        for name in ('OPENCODE_CONFIG', 'OPENCODE_CONFIG_DIR', 'XDG_CONFIG_HOME'):
            with self.subTest(name):
                self.install('codex', **{name: 'relative'})
                self.install('codex', '--uninstall', **{name: 'relative'})
        self.env['CODEX_HOME'] = 'relative'
        self.install('opencode')
        self.assertIn('must be absolute paths', self.install('codex', code=2).stderr)


class UninstallTests(HostCase):
    def test_uninstall_removes_plugin_and_marketplace_and_a_rerun_changes_nothing(self):
        self.install('all')
        self.calls()
        dry = self.install('all', '--uninstall', '--dry-run')
        self.assertEqual((self.calls(), dry.stdout.count('Would run:')), ([], 3))
        self.assertIn('results and consents were not changed', self.install('all', '--uninstall').stdout)
        self.assertEqual(self.calls(), ['codex plugin remove agent-braid@agent-braid', 'codex plugin marketplace remove agent-braid',
                                        'opencode plugin remove ' + self.SOURCE])
        self.assertIsNone(self.installed('codex'))
        self.assertEqual(json.loads(self.config.read_text()), {'plugins': []})
        self.assertIn('has no source of Agent Braid', self.install('all', '--uninstall').stdout)
        # Codex does not list a plugin whose marketplace is gone, so this one always runs; it changes nothing here.
        self.assertEqual(self.calls(), ['codex plugin remove agent-braid@agent-braid'])
        self.install('all')

    def test_a_codex_plugin_whose_marketplace_was_removed_first_is_removed(self):
        self.install('codex')
        subprocess.run([str(self.base / 'codex'), 'plugin', 'marketplace', 'remove', 'agent-braid'], env=self.env, check=True,
                       stdin=subprocess.DEVNULL)
        self.assertEqual(self.installed('codex'), 'one')
        self.install('codex', '--uninstall')
        self.assertIsNone(self.installed('codex'))

    def test_a_list_that_fails_is_not_an_empty_list(self):
        self.install('codex')
        self.calls()
        result = self.install('codex', '--uninstall', code=2, STUB_FAIL='plugin marketplace list')
        self.assertEqual(self.calls(), ['codex plugin remove agent-braid@agent-braid'])
        self.assertIsNone(self.installed('codex'))
        self.assertIn('  codex plugin marketplace remove agent-braid', result.stderr.splitlines())
        self.assertNotIn('does not list', result.stdout)
        self.install('codex', '--uninstall')
        self.calls()
        for answer in ('', 'Loading', '[ { "name": "x"', '{}', "[]'; exit 1; echo '"):
            with self.subTest(answer):
                self.host('claude', marketplaces=answer, plugins=answer)
                # What is known is still done for the other hosts.
                self.configure({'plugins': [self.SOURCE]})
                result = self.install('all', '--uninstall', code=2)
                self.assertEqual(self.calls(), ['codex plugin remove agent-braid@agent-braid', 'opencode plugin remove ' + self.SOURCE])
                lines = result.stderr.splitlines()
                self.assertIn('  claude plugin uninstall agent-braid@agent-braid --scope user', lines)
                self.assertIn('  claude plugin marketplace remove agent-braid', lines)
                self.assertNotIn('Claude Code does not list', result.stdout)

    def test_a_removal_that_fails_does_not_stop_the_others_and_is_named(self):
        self.install('all')
        self.host('claude', marketplaces=ClaudeUpdateTests.KNOWN, plugins=ClaudeUpdateTests.installed(VERSION))
        self.calls()
        result = self.install('all', '--uninstall', code=2, STUB_FAIL='plugin remove agent-braid@agent-braid')
        self.assertEqual(self.calls(), ['codex plugin remove agent-braid@agent-braid', 'codex plugin marketplace remove agent-braid',
                                        'claude plugin uninstall agent-braid@agent-braid --scope user',
                                        'claude plugin marketplace remove agent-braid', 'opencode plugin remove ' + self.SOURCE])
        self.assertEqual([line for line in result.stderr.splitlines() if line.startswith('  ')],
                         ['  codex plugin remove agent-braid@agent-braid'])
        self.assertEqual(json.loads(self.config.read_text()), {'plugins': []})

    def test_a_removal_that_fails_does_not_hide_a_host_whose_state_is_unknown(self):
        self.host('claude', marketplaces='Loading', plugins='Loading')
        self.configure({'plugins': [self.SOURCE]})
        result = self.install('all', '--uninstall', code=2, STUB_FAIL='plugin remove github:')
        self.assertEqual([line for line in result.stderr.splitlines() if line.startswith('  ')],
                         ['  claude plugin uninstall agent-braid@agent-braid --scope user', '  claude plugin marketplace remove agent-braid',
                          f"  opencode plugin remove '{self.SOURCE}'"])

    def test_a_configuration_that_a_removal_damages_does_not_hide_the_list(self):
        self.configure({'plugins': [self.SOURCE]})
        self.script('opencode', f"echo '{{' > '{self.config}'\n")
        result = self.install('all', '--uninstall', code=2, STUB_FAIL='plugin remove agent-braid@agent-braid')
        self.assertEqual([line for line in result.stderr.splitlines() if line.startswith('  ')],
                         ['  codex plugin remove agent-braid@agent-braid', '  opencode plugin list'])

    def test_uninstall_for_claude_code_runs_the_documented_commands(self):
        self.host('claude', marketplaces=ClaudeUpdateTests.KNOWN, plugins=ClaudeUpdateTests.installed(VERSION))
        self.install('claude', '--uninstall')
        self.assertEqual(self.calls(), ['claude plugin uninstall agent-braid@agent-braid --scope user',
                                        'claude plugin marketplace remove agent-braid'])

    def test_uninstall_removes_every_opencode_source_and_names_what_has_to_go_by_hand(self):
        self.configure({'plugins': [self.PINNED, 'x', self.SOURCE, self.SOURCE], 'mcp': {'agent-braid': {}}})
        result = self.install('opencode', '--uninstall', code=2)
        self.assertEqual(sorted(self.calls()), sorted('opencode plugin remove ' + source for source in (self.PINNED, self.SOURCE)))
        self.assertIn('delete the MCP server "agent-braid"', result.stderr)
        self.assertEqual(json.loads(self.config.read_text())['plugins'], ['x'])

    def test_uninstall_needs_a_host_and_takes_no_source(self):
        for options in ((), ('--host', 'codex', '--ref', 'x'), ('--host', 'codex', '--marketplace', self.URL + 'x'),
                        ('--host', 'claude', '--with-notices')):
            with self.subTest(options):
                self.assertEqual(self.run_installer('--uninstall', *options).returncode, 2)
                self.assertEqual(self.calls(), [])
