# SPDX-License-Identifier: AGPL-3.0-only
import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tarfile
import tempfile
import unittest
import zipfile
from unittest import mock
from agent_braid.plugin_package import inventory, verify_package
from scripts import build_native_plugin
from scripts.build_native_plugin import DISTRIBUTION_ATTRIBUTES, ROOT, VERSION, assemble, extract_runtime, prepare_bytecode, materialize_runtime_links


class PluginPackageTests(unittest.TestCase):
    def test_runtime_aliases_survive_native_managers_that_omit_symlinks(self):
        import shutil
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            runtime = root / 'runtime'; runtime.mkdir()
            binary = runtime / 'python3.12'; binary.write_bytes(b'executable fixture'); binary.chmod(0o755)
            (runtime / 'python').symlink_to('python3.12')
            aliases = materialize_runtime_links(runtime)
            self.assertEqual(aliases, [{'path': 'python', 'target': 'python3.12'}])
            self.assertFalse((runtime / 'python').is_symlink())
            self.assertEqual((runtime / 'python').read_bytes(), binary.read_bytes())
            self.assertTrue((runtime / 'python').stat().st_mode & 0o111)
            # Reproduce the native copier's regular-file-only behavior.
            installed = root / 'installed'; installed.mkdir()
            for path in runtime.iterdir():
                if not path.is_symlink(): shutil.copy2(path, installed / path.name)
            self.assertEqual(inventory(runtime), inventory(installed))
            (runtime / 'escape').symlink_to(root / 'installed/python')
            with self.assertRaisesRegex(ValueError, 'contained regular file'):
                materialize_runtime_links(runtime)
            self.assertTrue((runtime / 'escape').is_symlink())

    def test_runtime_aliases_are_listed_in_one_order_on_every_file_system(self):
        real, lists = Path.rglob, []
        for order in (sorted, lambda paths: sorted(paths, reverse=True)):
            with self.subTest(order), tempfile.TemporaryDirectory() as directory:
                runtime = Path(directory)
                (runtime / 'python3.12').write_bytes(b'executable fixture')
                for name in ('python', 'python3', 'a'):
                    (runtime / name).symlink_to('python3.12')
                with mock.patch.object(Path, 'rglob', lambda path, pattern: iter(order(real(path, pattern)))):
                    lists.append(materialize_runtime_links(runtime))
        self.assertEqual([alias['path'] for alias in lists[0]], ['a', 'python', 'python3'])
        self.assertEqual(lists[0], lists[1])

    def test_inventory_rejects_content_drift_and_tracks_directory_symlinks(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'assets').mkdir()
            (root / 'assets/data').write_text('original')
            (root / 'alias').symlink_to('assets', target_is_directory=True)
            files = inventory(root)
            self.assertEqual(files['alias'], {'link': 'assets'})
            (root / 'package-inventory.json').write_text(json.dumps({'schema': 'agent-braid-plugin-package/v1', 'version': 'test', 'files': files}))
            self.assertEqual(verify_package(root)['status'], 'verified')
            (root / 'assets/data').write_text('changed')
            with self.assertRaises(ValueError):
                verify_package(root)

    def _package_with_markers(self, directory):
        root = Path(directory)
        (root / 'assets').mkdir()
        (root / 'assets/data').write_text('original')
        (root / 'package-inventory.json').write_text(json.dumps({
            'schema': 'agent-braid-plugin-package/v1', 'version': 'test', 'files': inventory(root)}))
        markers = root / '.in_use'
        markers.mkdir()
        return root, markers

    def test_host_in_use_markers_are_tolerated(self):
        with tempfile.TemporaryDirectory() as directory:
            root, markers = self._package_with_markers(directory)
            (markers / '10785').write_text('{"pid":10785,"procStart":"Fri Oct 23 07:34:53 2026"}')
            (markers / '4096').write_bytes(b'x' * 4096)
            self.assertEqual(verify_package(root)['status'], 'verified')

    def test_unsupported_host_marker_entries_are_refused(self):
        cases = {
            'non-numeric name': lambda m: (m / 'not-a-pid').write_text('{}'),
            'non-ascii digits': lambda m: (m / '\u0661\u0662\u0663').write_text('{}'),
            'oversized marker': lambda m: (m / '123').write_bytes(b'x' * 4097),
            'symlinked marker': lambda m: (m / '124').symlink_to(m.parent / 'assets/data'),
            'directory marker': lambda m: (m / '125').mkdir(),
            'fifo marker': lambda m: __import__('os').mkfifo(m / '126'),
            'nested entry': lambda m: ((m / '127').mkdir(), (m / '127/nested').write_text('{}')),
        }
        for label, make in cases.items():
            with self.subTest(label), tempfile.TemporaryDirectory() as directory:
                root, markers = self._package_with_markers(directory)
                make(markers)
                with self.assertRaisesRegex(ValueError, 'host marker'):
                    verify_package(root)

    def test_marker_directory_must_be_a_real_root_directory(self):
        with tempfile.TemporaryDirectory() as directory:
            root, markers = self._package_with_markers(directory)
            markers.rmdir()
            markers.write_text('{}')
            with self.assertRaisesRegex(ValueError, 'host marker'):
                verify_package(root)
        with tempfile.TemporaryDirectory() as directory:
            root, markers = self._package_with_markers(directory)
            markers.rmdir()
            markers.symlink_to(root / 'assets', target_is_directory=True)
            with self.assertRaisesRegex(ValueError, 'host marker'):
                verify_package(root)
        with tempfile.TemporaryDirectory() as directory:
            root, markers = self._package_with_markers(directory)
            nested = root / 'assets/.in_use'
            nested.mkdir()
            (nested / '1').write_text('{}')
            with self.assertRaisesRegex(ValueError, 'inventory changed'):
                verify_package(root)

    def test_marker_removed_by_host_during_the_walk_is_skipped(self):
        from unittest import mock
        with tempfile.TemporaryDirectory() as directory:
            root, markers = self._package_with_markers(directory)
            marker = markers / '10785'
            marker.write_text('{}')
            real_rglob = Path.rglob

            def rglob_then_host_exits(self, pattern):
                for path in real_rglob(self, pattern):
                    if path.name == marker.name and marker.exists():
                        marker.unlink()
                    yield path
            with mock.patch.object(Path, 'rglob', rglob_then_host_exits):
                self.assertEqual(verify_package(root)['status'], 'verified')

    def test_build_inventory_does_not_hide_marker_shaped_files(self):
        with tempfile.TemporaryDirectory() as directory:
            root, markers = self._package_with_markers(directory)
            (markers / '1').write_text('{}')
            self.assertIn('.in_use/1', inventory(root))
            self.assertNotIn('.in_use/1', inventory(root, allow_host_markers=True))

    def test_extract_rejects_hash_and_traversal_but_omits_unused_cyclic_terminfo(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / 'runtime.tar.gz'
            with tarfile.open(path, 'w:gz') as stream:
                member = tarfile.TarInfo('python/bin/python3.12'); member.size = 3
                stream.addfile(member, io.BytesIO(b'app'))
                member = tarfile.TarInfo('python/share/terminfo/c/cycle'); member.type = tarfile.SYMTYPE; member.linkname = 'cycle'
                stream.addfile(member)
            expected = hashlib.sha256(path.read_bytes()).hexdigest()
            with self.assertRaises(ValueError):
                extract_runtime(path, root / 'bad', '0' * 64)
            result = extract_runtime(path, root / 'good', expected)
            self.assertEqual((result / 'bin/python3.12').read_bytes(), b'app')
            self.assertFalse((result / 'share/terminfo').exists())
            with tarfile.open(path, 'w:gz') as stream:
                member = tarfile.TarInfo('python/../../escape'); member.size = 3
                stream.addfile(member, io.BytesIO(b'bad'))
            with self.assertRaises((ValueError, tarfile.FilterError)):
                extract_runtime(path, root / 'unsafe', hashlib.sha256(path.read_bytes()).hexdigest())
            self.assertFalse((root / 'escape').exists())

    def test_build_rejects_output_through_a_symlink_into_checkout(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'alias').symlink_to(ROOT, target_is_directory=True)
            with self.assertRaisesRegex(ValueError, 'outside the source checkout'):
                assemble(root / 'alias/should-never-exist', root / 'cache')
            self.assertFalse((ROOT / 'should-never-exist').exists())

    def test_fifo_inventory_is_refused_before_open(self):
        import os
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            os.mkfifo(root / 'package-inventory.json', 0o600)
            with self.assertRaisesRegex(ValueError, 'Invalid package inventory'):
                verify_package(root)

    def test_missing_or_malformed_version_is_a_bounded_refusal(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for version in (None, 42, ''):
                (root / 'package-inventory.json').write_text(json.dumps({
                    'schema': 'agent-braid-plugin-package/v1', 'files': {}, 'version': version}))
                with self.assertRaisesRegex(ValueError, 'version'):
                    verify_package(root)

    def test_distribution_git_checkout_preserves_runtime_crlf_bytes(self):
        import subprocess
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / 'source'; clone = root / 'clone'
            subprocess.run(['git', 'init', '-q', str(source)], check=True)
            subprocess.run(['git', '-C', str(source), 'config', 'core.autocrlf', 'true'], check=True)
            (source / '.gitattributes').write_text(DISTRIBUTION_ATTRIBUTES)
            original = b'wheel,RECORD,bytes\r\nexact,checksum,data\r\n'
            (source / 'RECORD').write_bytes(original)
            subprocess.run(['git', '-C', str(source), 'add', '.'], check=True)
            subprocess.run(['git', '-C', str(source), '-c', 'user.name=Fixture', '-c',
                            'user.email=fixture@example.invalid', 'commit', '-qm', 'fixture'], check=True)
            subprocess.run(['git', 'clone', '-q', '--no-local', str(source), str(clone)], check=True)
            subprocess.run(['git', '-C', str(clone), 'config', 'core.autocrlf', 'true'], check=True)
            subprocess.run(['git', '-C', str(clone), 'checkout-index', '--all', '--force'], check=True)
            self.assertEqual((clone / 'RECORD').read_bytes(), original)

    @unittest.skipUnless(__import__('sys').version_info[:2] == (3, 12), 'native build requires Python 3.12')
    def test_hash_bytecode_remains_unchanged_after_source_timestamp_changes(self):
        import os
        import subprocess
        import sys
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            library = root / 'lib/python3.12'; library.mkdir(parents=True)
            source = library / 'canary.py'; source.write_text('VALUE = 42\n')
            prepare_bytecode(root, 'fixture')
            cache = library / '__pycache__/canary.cpython-312.pyc'
            before = cache.read_bytes()
            self.assertEqual(int.from_bytes(before[4:8], 'little'), 3)
            os.utime(source, (1, 1))
            code = f'import sys; sys.path.insert(0, {str(library)!r}); import canary; assert canary.VALUE == 42'
            subprocess.run([sys.executable, '-I', '-c', code], check=True)
            self.assertEqual(cache.read_bytes(), before)


class BuildWorkflowTests(unittest.TestCase):
    """The CI job that builds the plugin twice (.github/workflows/plugin-build.yml)."""
    TEXT = (ROOT / '.github/workflows/plugin-build.yml').read_text(encoding='utf-8')
    # Stands in for the builder: records its HOME, checkout and cache, and writes one file and one digest.
    BUILDER = """#!/bin/sh
printf '%s %s %s\\n' "$HOME" "$1" "$5" >> "$BUILD_LOG"
mkdir -p "$3" "$3-source"
case "$HOME" in */second/home) file=$SECOND_FILE digest=$SECOND_DIGEST source=$SECOND_SOURCE ;; *) file=a digest=a source=a ;; esac
echo "$file" > "$3/file"
echo "$source" > "$3-source/source.tar.gz"
shift 5
echo "$*" >> "$BUILD_LOG.options"
printf '{\\n  "treeSha256": "%s",\\n}\\n' "$(printf "%064d" 0 | tr 0 "$digest")"
"""

    def run_step(self, **second):
        block = self.TEXT.split('      - name: Build twice and compare the digests\n', 1)[1]
        body = block.split('        run: |\n', 1)[1].split('\n      - name:', 1)[0]
        script = '\n'.join(line[10:] for line in body.splitlines()).replace('${{ matrix.os }}', 'fixture')
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        base = Path(directory.name)
        checkout = base / 'checkout'
        subprocess.run(['git', 'init', '-q', str(checkout)], check=True)
        subprocess.run(['git', '-C', str(checkout), '-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.invalid',
                        'commit', '-q', '--allow-empty', '-m', 'fixture'], check=True)
        python = base / 'temp/plugin/venv/bin/python'
        python.parent.mkdir(parents=True)
        python.write_text(self.BUILDER)
        python.chmod(0o755)
        environment = {**os.environ, 'HOME': str(base / 'runner'), 'GITHUB_WORKSPACE': str(checkout),
                       'RUNNER_TEMP': str(base / 'temp'), 'GITHUB_STEP_SUMMARY': str(base / 'summary'),
                       'BUILD_LOG': str(base / 'log'), 'SECOND_FILE': 'a', 'SECOND_DIGEST': 'a', 'SECOND_SOURCE': 'a', 'VARIANT': 'none', **second}
        result = subprocess.run(['bash', '--noprofile', '--norc', '-eo', 'pipefail', '-c', script], cwd=checkout,
                                env=environment, capture_output=True, text=True)
        calls = [line.split() for line in (base / 'log').read_text().splitlines()]
        self.options = (base / 'log.options').read_text().splitlines()
        return result, calls, str(base / 'runner')

    def test_two_builds_use_a_home_a_checkout_and_a_cache_of_their_own(self):
        result, calls, runner_home = self.run_step()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('treeSha256 on fixture, notices none: ' + 'a' * 64, result.stdout)
        self.assertEqual(len(calls), 2)
        for first, second in zip(*calls):
            self.assertNotEqual(first, second)
        self.assertNotIn(runner_home, [call[0] for call in calls])

    def test_each_variant_of_the_notices_companion_is_built_twice_with_its_option(self):
        self.assertIn('        variant: [none, inbox, full]\n', self.TEXT)
        for variant, option in (('none', ''), ('inbox', '--include-notices inbox'), ('full', '--include-notices')):
            with self.subTest(variant):
                self.assertEqual(self.run_step(VARIANT=variant)[0].returncode, 0)
                self.assertEqual(self.options, [option, option])

    def test_a_different_file_digest_or_source_archive_fails_the_step(self):
        for second in ({'SECOND_FILE': 'b'}, {'SECOND_DIGEST': 'b'}, {'SECOND_SOURCE': 'b'}):
            with self.subTest(second):
                self.assertNotEqual(self.run_step(**second)[0].returncode, 0)

    def test_the_source_archive_goes_with_the_build_to_the_qualification(self):
        work = '"$RUNNER_TEMP/plugin'
        self.assertIn(f'          tar -czf {work}/agent-braid-plugin.tar.gz" -C "$first" build build-source files.sha256 "$inventory"\n', self.TEXT)
        qualification = (ROOT / '.github/workflows/plugin-qualification.yml').read_text(encoding='utf-8')
        self.assertIn('          tar -xzf "$work/artifact/agent-braid-plugin.tar.gz" -C "$work/first" build build-source\n', qualification)
        self.assertIn('            --source-archive "$work/first/build-source/agent-braid-$VERSION-source.tar.gz" \\\n', qualification)

    def test_actions_are_pinned_and_the_token_only_reads(self):
        uses = re.findall(r'uses: *(\S+)', self.TEXT)
        self.assertEqual(len(uses), 5)
        for action in uses:
            self.assertRegex(action, r'^actions/[a-z-]+@[0-9a-f]{40}$')
        # Only the job that attests has more; tests/test_release_attestation.py checks what that job is.
        self.assertEqual(re.findall(r'^( *)permissions:\n((?:\1  \S.*\n)+)', self.TEXT, re.MULTILINE),
                         [('', '  contents: read\n'), ('    ', '      id-token: write\n      attestations: write\n')])
        self.assertEqual(self.TEXT.count(': write'), 2)
        self.assertIn('persist-credentials: false\n', self.TEXT)
        self.assertIn('        os: [macos-15, ubuntu-24.04]\n', self.TEXT)
        self.assertIn('    runs-on: ${{ matrix.os }}\n', self.TEXT)
        self.assertIn('--require-hashes -r requirements-build.txt\n', self.TEXT)

    def test_a_change_to_a_file_that_shapes_the_build_runs_the_job(self):
        filters = re.findall(r'    paths:\n((?:      - .*\n)+)', self.TEXT)
        self.assertEqual(len(filters), 2)
        self.assertEqual(filters[0], filters[1])
        for path in ('agent_braid/**', 'integrations/agent-braid/**', 'integrations/agent-braid-notify/**', 'integrations/agent-braid-view/web/**',
                     'integrations/plugin-dist/README.md', 'scripts/build_native_plugin.py', 'build_support.py', 'MANIFEST.in', 'pyproject.toml',
                     'requirements-build.txt', 'requirements-native-plugin.txt', '.github/workflows/plugin-build.yml',
                     'scripts/run_false_safe_corpus.py', 'examples/analysis/false-safe-corpus.json',
                     'scripts/reproduce_native_plugin.py', 'examples/analysis/file-edits.json'):
            self.assertIn(f'      - "{path}"\n', filters[0])

    def test_the_package_is_reproduced_without_a_host_before_the_upload(self):
        steps = re.findall(r'      - name: (.*)\n', self.TEXT)
        self.assertLess(steps.index('Reproduce the package without a host'), steps.index('Pack the build'))
        # It installs packages without hashes: never beside a build that is still to be packed.
        self.assertLess(steps.index('Upload the build'), steps.index('Run the tests of the server that need the MCP SDK on macOS'))
        block = self.TEXT.split('      - name: Reproduce the package without a host\n', 1)[1]
        body = block.split('        run: |\n', 1)[1].split('\n\n      #', 1)[0]
        script = '\n'.join(line[10:] for line in body.splitlines())
        platform = {('Darwin', 'arm64'): 'macos-arm64', ('Linux', 'x86_64'): 'linux-x86_64'}.get(
            (os.uname().sysname, os.uname().machine))
        if platform is None:
            self.skipTest('no packaged runtime for this platform')
        for body, passes in (('exit 0', True), ('exit 1', False), ('echo changed >> "$0"', False),
                             ('touch "${0%/*}/added"', False)):
            with self.subTest(body), tempfile.TemporaryDirectory() as name:
                base = Path(name)
                build = base / 'plugin/first/build'
                python = build / 'plugins/agent-braid/runtime' / platform / 'bin/python3.12'
                python.parent.mkdir(parents=True)
                python.write_text(f'#!/bin/sh\nprintf "%s\\n" "$@" > "$RUNNER_TEMP/arguments"\n{body}\n')
                python.chmod(0o755)
                files = subprocess.run('find . -type f -print0 | LC_ALL=C sort -z | xargs -0 shasum -a 256', shell=True,
                                       cwd=build, capture_output=True, check=True).stdout
                (base / 'plugin/first/files.sha256').write_bytes(files)
                result = subprocess.run(['bash', '--noprofile', '--norc', '-eo', 'pipefail', '-c', script], cwd=base,
                                        env={**os.environ, 'RUNNER_TEMP': name}, capture_output=True, text=True)
                self.assertEqual(result.returncode == 0, passes, result.stderr)
                arguments = (base / 'arguments').read_text().splitlines()
                self.assertEqual(arguments[:3], ['-I', '-B', 'scripts/reproduce_native_plugin.py'])
                self.assertEqual(arguments[arguments.index('--marketplace') + 1], str(build))
                self.assertFalse([item for item in arguments if item.endswith('-executable')])

    def test_the_macos_leg_runs_the_modules_that_need_the_mcp_sdk(self):
        block = self.TEXT.split('      - name: Run the tests of the server that need the MCP SDK on macOS\n', 1)[1]
        step = block.split('\n\n', 1)[0]
        self.assertIn("if: ${{ runner.os == 'macOS' && matrix.variant == 'none' }}\n", step)
        self.assertIn("pip install '.[tooling]' -r requirements-dev.txt\n", step)
        self.assertIn('tooling = ["mcp==2.3.0"]\n', (ROOT / 'pyproject.toml').read_text())
        self.assertIn('-m unittest tests.test_plugin_mcp tests.test_plugin_mcp_connection tests.test_reproduce_native_plugin -v', step)

    # Stands in for the runtime of the build: records its HOME and arguments, prints a corpus result.
    RUNTIME = """#!/bin/sh
printf '%s|%s\n' "$HOME" "$*" >> "$CORPUS_LOG"
printf '{\n  "analyzerSource": "%s",\n  "caseCount": 88,\n  "corpusSha256": "abc",\n  "falseSafeCount": %s,\n' \
  "$CORPUS_SOURCE" "$CORPUS_FALSE_SAFE"
printf '  "mismatchCount": %s\n}\n' "$CORPUS_FALSE_SAFE"
exit "$CORPUS_EXIT"
"""

    def run_corpus_step(self, **changed):
        block = self.TEXT.split('      - name: Run the false-safe corpus on the build\n', 1)[1]
        body = block.split('        run: |\n', 1)[1].split('\n      - name:', 1)[0].split('\n\n      #', 1)[0]
        script = '\n'.join(line[10:] for line in body.splitlines()).replace('${{ matrix.os }}', 'fixture')
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        base = Path(directory.name)
        platform = {('Darwin', 'arm64'): 'macos-arm64', ('Linux', 'x86_64'): 'linux-x86_64'}.get(
            (os.uname().sysname, os.uname().machine))
        if platform is None:
            self.skipTest('no packaged runtime for this platform')
        python = base / 'temp/plugin/first/build/plugins/agent-braid/runtime' / platform / 'bin/python3.12'
        python.parent.mkdir(parents=True)
        python.write_text(self.RUNTIME)
        python.chmod(0o755)
        environment = {**os.environ, 'HOME': str(base / 'runner'), 'RUNNER_TEMP': str(base / 'temp'),
                       'GITHUB_STEP_SUMMARY': str(base / 'summary'), 'CORPUS_LOG': str(base / 'log'),
                       'CORPUS_SOURCE': 'installed', 'CORPUS_FALSE_SAFE': '0', 'CORPUS_EXIT': '0', **changed}
        result = subprocess.run(['bash', '--noprofile', '--norc', '-eo', 'pipefail', '-c', script], cwd=base,
                                env=environment, capture_output=True, text=True)
        summary = (base / 'summary').read_text() if (base / 'summary').exists() else ''
        return result, (base / 'log').read_text().splitlines(), summary, str(base / 'runner')

    def test_the_corpus_runs_on_the_runtime_of_the_build_before_the_upload(self):
        steps = re.findall(r'      - name: (.*)\n', self.TEXT)
        corpus = steps.index('Run the false-safe corpus on the build')
        self.assertLess(steps.index('Check the package with its own runtime'), corpus)
        self.assertLess(corpus, steps.index('Pack the build'))
        self.assertLess(corpus, steps.index('Upload the build'))
        self.assertNotIn('continue-on-error', self.TEXT)
        self.assertNotIn('if: always()', self.TEXT)
        result, calls, summary, runner_home = self.run_corpus_step()
        self.assertEqual(result.returncode, 0, result.stderr)
        (call,) = calls
        home, arguments = call.split('|')
        self.assertEqual(arguments, '-I -B scripts/run_false_safe_corpus.py --installed')
        self.assertNotEqual(home, runner_home)
        self.assertIn('falseSafeCount 0', summary)
        self.assertIn('cases 88', summary)
        self.assertIn('corpus "abc"', summary)

    def test_a_false_safe_answer_a_mismatch_or_the_checkout_package_fails_the_step(self):
        for changed in ({'CORPUS_EXIT': '1', 'CORPUS_FALSE_SAFE': '2'}, {'CORPUS_EXIT': '2'}, {'CORPUS_EXIT': '64'},
                        {'CORPUS_FALSE_SAFE': '1'}, {'CORPUS_SOURCE': 'checkout'}):
            with self.subTest(changed):
                self.assertNotEqual(self.run_corpus_step(**changed)[0].returncode, 0)


WORKFLOW_FIXTURE = {'braid-gate.js': b"export const meta = { name: 'braid-gate' }\n",
                    'lib/helper.js': b'export const helper = 1\n'}


_REAL_RUN = subprocess.run


def _fake_run(command, **options):
    """Stand in for the wheel build and pip installs; Git calls stay real. No network is used."""
    command = [str(x) for x in command]
    if command[0] == 'git':
        return _REAL_RUN(command, **options)
    if '--wheel' in command:
        outdir = Path(command[command.index('--outdir') + 1])
        outdir.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(outdir / 'agent_braid-0-py3-none-any.whl', 'w') as archive:
            archive.writestr('agent_braid/__init__.py', 'fixture wheel')


def _fake_extract(archive, destination, expected):
    runtime = Path(destination) / 'python'
    (runtime / 'lib/python3.12/site-packages').mkdir(parents=True)
    return runtime


class WheelDigestTests(unittest.TestCase):
    def test_the_umask_of_the_checkout_does_not_change_it_and_the_contents_do(self):
        def digest(*members):
            with tempfile.TemporaryDirectory() as name:
                wheel = Path(name) / 'fixture.whl'
                with zipfile.ZipFile(wheel, 'w') as archive:
                    for filename, text, mode in members:
                        member = zipfile.ZipInfo(filename)
                        member.external_attr = (0o100000 | mode) << 16
                        archive.writestr(member, text)
                return build_native_plugin.wheel_digest(wheel)
        first = digest(('a.py', 'a', 0o644), ('b', 'b', 0o755))
        self.assertEqual(first, digest(('a.py', 'a', 0o664), ('b', 'b', 0o775)))
        for other in ((('a.py', 'x', 0o644), ('b', 'b', 0o755)), (('c.py', 'a', 0o644), ('b', 'b', 0o755)),
                      (('a.py', 'a', 0o755), ('b', 'b', 0o755)), (('a.py', 'a', 0o644),)):
            self.assertNotEqual(first, digest(*other))


class WorkflowPackagingTests(unittest.TestCase):
    """Opt-in packaging of the Claude-only workflow component (SPEC-052 REQ-011)."""

    @classmethod
    def setUpClass(cls):
        cls.scratch = tempfile.TemporaryDirectory()
        base = Path(cls.scratch.name)
        cls.fixture = base / 'workflows'
        for name, data in WORKFLOW_FIXTURE.items():
            (cls.fixture / name).parent.mkdir(parents=True, exist_ok=True)
            (cls.fixture / name).write_bytes(data)
        subprocess.run(['git', 'init', '-q', str(base)], check=True)
        (cls.fixture / 'ignored.local').write_text('secret\n')
        (cls.fixture / 'untracked.js').write_text('export {}\n')
        (cls.fixture / 'link.js').symlink_to(base / 'outside')
        (base / '.gitignore').write_text('ignored.local\n__pycache__/\n')
        subprocess.run(['git', '-C', str(base), 'add', '-f', '--'] +
                       ['workflows/' + x for x in WORKFLOW_FIXTURE], check=True)
        cls.default = cls._build(base / 'default')
        cls.opt_in = cls._build(base / 'opt-in', include_workflows=True)
        cls.opt_in_again = cls._build(base / 'opt-in-again', include_workflows=True)

    @classmethod
    def tearDownClass(cls):
        cls.scratch.cleanup()

    @classmethod
    def _build(cls, output, **options):
        base = Path(cls.scratch.name)
        with mock.patch.object(build_native_plugin, 'WORKFLOWS_SOURCE', cls.fixture), \
                mock.patch.object(build_native_plugin.subprocess, 'run', _fake_run), \
                mock.patch.object(build_native_plugin, '_download'), \
                mock.patch.object(build_native_plugin, 'extract_runtime', _fake_extract), \
                mock.patch.object(build_native_plugin, 'prepare_bytecode', return_value={'mode': 'fixture'}):
            result = assemble(output, base / 'cache', platforms=['macos-arm64'], allow_dirty=True, **options)
        return Path(result['plugin'])

    def test_default_build_excludes_workflows_and_verifies(self):
        self.assertFalse((self.default / 'workflows').exists())
        self.assertFalse((self.default / 'ENGINEERING-ONLY.json').exists())
        self.assertFalse([x for x in inventory(self.default) if x.startswith('workflows/')])
        self.assertEqual(verify_package(self.default)['status'], 'verified')
        provenance = json.loads((self.default / 'provenance.json').read_text())
        self.assertNotIn('engineeringOnly', provenance)

    def test_opt_in_ships_only_tracked_regular_files(self):
        shipped = sorted(x for x in inventory(self.opt_in) if x.startswith('workflows/'))
        self.assertEqual(shipped, sorted('workflows/' + x for x in WORKFLOW_FIXTURE))
        for name in ('ignored.local', 'untracked.js', 'link.js'):
            self.assertFalse((self.opt_in / 'workflows' / name).exists(), name)

    def test_tracked_symlink_in_workflow_source_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            subprocess.run(['git', 'init', '-q', str(root)], check=True)
            (root / 'w').mkdir()
            (root / 'w/a.js').write_text('export {}\n')
            (root / 'w/link.js').symlink_to(root / 'w/a.js')
            subprocess.run(['git', '-C', str(root), 'add', '-A'], check=True)
            with self.assertRaisesRegex(ValueError, 'tracked regular file'):
                build_native_plugin.copy_tracked_workflows(root / 'w', root / 'out')

    def test_tracked_file_below_a_directory_replaced_by_a_symlink_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            subprocess.run(['git', 'init', '-q', str(root)], check=True)
            (root / 'w/sub').mkdir(parents=True)
            (root / 'w/sub/a.js').write_text('export {}\n')
            subprocess.run(['git', '-C', str(root), 'add', '-A'], check=True)
            (root / 'outside').mkdir()
            (root / 'outside/a.js').write_text('export const outside = 1\n')
            shutil.rmtree(root / 'w/sub')
            (root / 'w/sub').symlink_to(root / 'outside')
            with self.assertRaisesRegex(ValueError, 'tracked regular file'):
                build_native_plugin.copy_tracked_workflows(root / 'w', root / 'out')
            self.assertFalse((root / 'out').exists())

    def test_workflow_source_without_tracked_files_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            subprocess.run(['git', 'init', '-q', str(root)], check=True)
            (root / 'w').mkdir()
            (root / 'w/untracked.js').write_text('export {}\n')
            with self.assertRaisesRegex(ValueError, 'no tracked files'):
                build_native_plugin.copy_tracked_workflows(root / 'w', root / 'out')

    def test_copy_preserves_the_executable_bit(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            subprocess.run(['git', 'init', '-q', str(root)], check=True)
            (root / 'w').mkdir()
            (root / 'w/run.js').write_text('export {}\n')
            (root / 'w/run.js').chmod(0o755)
            (root / 'w/plain.js').write_text('export {}\n')
            (root / 'w/plain.js').chmod(0o644)
            subprocess.run(['git', '-C', str(root), 'add', '-A'], check=True)
            build_native_plugin.copy_tracked_workflows(root / 'w', root / 'out')
            self.assertEqual((root / 'out/run.js').stat().st_mode & 0o777, 0o755)
            self.assertEqual((root / 'out/plain.js').stat().st_mode & 0o777, 0o644)

    def test_tracked_but_deleted_workflow_file_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            subprocess.run(['git', 'init', '-q', str(root)], check=True)
            (root / 'w').mkdir()
            (root / 'w/a.js').write_text('export {}\n')
            subprocess.run(['git', '-C', str(root), 'add', '-A'], check=True)
            (root / 'w/a.js').unlink()
            with self.assertRaisesRegex(ValueError, 'tracked regular file'):
                build_native_plugin.copy_tracked_workflows(root / 'w', root / 'out')

    def test_default_source_archive_holds_only_tracked_files(self):
        tracked = set(subprocess.check_output(['git', 'ls-files', '--cached', '-z'], cwd=ROOT,
                                              text=True).split('\0'))
        market = self.default.parent.parent
        archive = next(market.with_name(market.name + '-source').glob('*-source.tar.gz'))
        with tarfile.open(archive) as stream:
            names = set(stream.getnames())
        self.assertFalse(names - tracked)
        self.assertFalse((self.default / 'workflows').exists())

    def test_opt_in_copies_the_workflow_tree_with_stable_inventory_entries(self):
        files = inventory(self.opt_in)
        for name, data in WORKFLOW_FIXTURE.items():
            self.assertEqual((self.opt_in / 'workflows' / name).read_bytes(), data)
            self.assertEqual(files['workflows/' + name]['sha256'], hashlib.sha256(data).hexdigest())
        self.assertEqual(sorted(x for x in files if x.startswith('workflows/')),
                         sorted('workflows/' + x for x in WORKFLOW_FIXTURE))
        self.assertEqual(verify_package(self.opt_in)['status'], 'verified')

    def test_two_opt_in_builds_have_identical_inventories(self):
        first, second = inventory(self.opt_in), inventory(self.opt_in_again)
        self.assertEqual(first, second)

    def test_opt_in_is_marked_engineering_only_and_keeps_the_version(self):
        marker = json.loads((self.opt_in / 'ENGINEERING-ONLY.json').read_text())
        self.assertEqual(marker['component'], 'workflows')
        self.assertIs(marker['releasable'], False)
        provenance = json.loads((self.opt_in / 'provenance.json').read_text())
        self.assertEqual(provenance['engineeringOnly']['component'], 'workflows')
        for plugin in (self.default, self.opt_in):
            self.assertEqual(provenance['version'], VERSION)
            self.assertEqual(json.loads((plugin / '.claude-plugin/plugin.json').read_text())['version'], VERSION)
            self.assertEqual(json.loads((plugin / 'plugin.json').read_text())['version'], VERSION)
            self.assertEqual(json.loads((plugin / 'package-inventory.json').read_text())['version'], VERSION)
        self.assertEqual(VERSION, '0.1.0-alpha.10')  # the one literal of the tests; a new version changes it here

    def test_plugin_status_reports_the_version_the_build_stamps(self):
        from agent_braid.plugin_mcp import PluginRouter
        with tempfile.TemporaryDirectory() as home:
            status = PluginRouter(Path(home).resolve(), self.default).status()
        self.assertEqual(status['pluginVersion'], VERSION)
        self.assertNotEqual(status['version'], status['pluginVersion'])

    def test_opt_in_leaves_manifests_mcp_and_skills_byte_identical(self):
        names = ['plugin.json', '.claude-plugin/plugin.json', 'mcp.json', '.mcp.json', 'launch']
        names += [x for x in inventory(self.default) if x.startswith('skills/')]
        # Five product skills plus setup and telemetry-audit, in both builds; harness is opt-in (SPEC-080).
        self.assertEqual(len([x for x in names if x.endswith('/SKILL.md')]), 7)
        for name in names:
            self.assertEqual((self.opt_in / name).read_bytes(), (self.default / name).read_bytes(), name)
        before, after = inventory(self.default), inventory(self.opt_in)
        extra = set(after) - set(before)
        self.assertEqual(extra, {'ENGINEERING-ONLY.json'} | {'workflows/' + x for x in WORKFLOW_FIXTURE})
        self.assertEqual(set(before) - set(after), set())
        for name in set(before) - {'provenance.json'}:
            self.assertEqual(before[name], after[name], name)

    def test_claude_manifest_declares_no_workflows_override_and_no_other_components(self):
        for plugin in (self.default, self.opt_in):
            manifest = json.loads((plugin / '.claude-plugin/plugin.json').read_text())
            portable = json.loads((plugin / 'plugin.json').read_text())
            for key in ('workflows', 'hooks', 'mods', 'agents', 'monitors'):
                self.assertNotIn(key, manifest)
                self.assertNotIn(key, portable)
            self.assertEqual(sorted(x for x in inventory(plugin)
                                    if x.split('/')[0] in ('hooks', 'mods', 'agents', 'monitors')), [])
        self.assertIn('mcpServers', json.loads((self.opt_in / '.mcp.json').read_text()))

    def test_verification_rejects_missing_altered_and_extra_workflow_files(self):
        def missing(root): (root / 'workflows/braid-gate.js').unlink()
        def altered(root): (root / 'workflows/braid-gate.js').write_bytes(b'export const meta = {}\n')
        def extra(root): (root / 'workflows/extra.js').write_text('export {}\n')
        def missing_directory(root): shutil.rmtree(root / 'workflows/lib')
        for label, change in (('missing', missing), ('altered', altered), ('extra', extra),
                              ('missing directory', missing_directory)):
            with self.subTest(label), tempfile.TemporaryDirectory() as directory:
                copy = Path(directory) / 'plugin'
                shutil.copytree(self.opt_in, copy)
                self.assertEqual(verify_package(copy)['status'], 'verified')
                change(copy)
                with self.assertRaisesRegex(ValueError, 'inventory changed'):
                    verify_package(copy)

    def test_engineering_marker_and_workflow_directory_must_agree(self):
        build_native_plugin.verify_engineering_marker(self.default)
        build_native_plugin.verify_engineering_marker(self.opt_in)
        with tempfile.TemporaryDirectory() as directory:
            copy = Path(directory) / 'plugin'
            shutil.copytree(self.opt_in, copy)
            (copy / 'ENGINEERING-ONLY.json').unlink()
            with self.assertRaisesRegex(ValueError, 'engineering-only'):
                build_native_plugin.verify_engineering_marker(copy)
        with tempfile.TemporaryDirectory() as directory:
            copy = Path(directory) / 'plugin'
            shutil.copytree(self.default, copy)
            (copy / 'ENGINEERING-ONLY.json').write_text('{}')
            with self.assertRaisesRegex(ValueError, 'engineering-only'):
                build_native_plugin.verify_engineering_marker(copy)

    def test_engineering_marker_content_must_match(self):
        for label, change in (('releasable', {'releasable': True}), ('reason', {'reason': 'altered'})):
            with self.subTest(label), tempfile.TemporaryDirectory() as directory:
                copy = Path(directory) / 'plugin'
                shutil.copytree(self.opt_in, copy)
                marker = copy / 'ENGINEERING-ONLY.json'
                marker.write_text(json.dumps({**json.loads(marker.read_text()), **change}))
                with self.assertRaisesRegex(ValueError, 'engineering-only'):
                    build_native_plugin.verify_engineering_marker(copy)

    def test_assemble_verifies_the_engineering_marker(self):
        with mock.patch.object(build_native_plugin, 'verify_engineering_marker',
                               side_effect=ValueError('marker check ran')) as check:
            with self.assertRaisesRegex(ValueError, 'marker check ran'):
                self._build(Path(self.scratch.name) / 'marker-wiring', include_workflows=True)
        check.assert_called_once()

    def test_opt_in_requires_an_existing_workflow_directory(self):
        with tempfile.TemporaryDirectory() as directory:
            missing = Path(directory) / 'absent'
            with mock.patch.object(build_native_plugin, 'WORKFLOWS_SOURCE', missing):
                with self.assertRaisesRegex(ValueError, 'workflow'):
                    assemble(Path(directory) / 'out', Path(directory) / 'cache', allow_dirty=True,
                             include_workflows=True)
            self.assertFalse((Path(directory) / 'out').exists())

    def test_command_line_flag_is_explicit_and_off_by_default(self):
        with mock.patch.object(build_native_plugin, 'assemble', return_value={}) as built, \
                mock.patch.object(build_native_plugin.sys, 'argv', ['build', '--output', 'o', '--cache', 'c']):
            with contextlib.redirect_stdout(io.StringIO()):
                build_native_plugin.main()
        self.assertFalse(built.call_args.kwargs['include_workflows'])
        with mock.patch.object(build_native_plugin, 'assemble', return_value={}) as built, \
                mock.patch.object(build_native_plugin.sys, 'argv',
                                  ['build', '--output', 'o', '--cache', 'c', '--include-workflows']):
            with contextlib.redirect_stdout(io.StringIO()):
                build_native_plugin.main()
        self.assertTrue(built.call_args.kwargs['include_workflows'])
