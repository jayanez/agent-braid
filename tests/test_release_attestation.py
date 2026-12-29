# SPDX-License-Identifier: AGPL-3.0-only
"""The attestation of a release: what the workflow attests, and that the published check refuses anything else.

``gh`` and ``git clone`` are stand-ins, so these tests say nothing about GitHub or its signatures. The stand-in accepts a file only by
its SHA-256 and with the exact conditions. The workflow itself verifies its real statement, and that a changed copy is refused.
"""
import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest

from scripts.build_native_plugin import _json

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = (ROOT / '.github/workflows/plugin-build.yml').read_text(encoding='utf-8')
GUIDE = (ROOT / 'docs/tooling/NATIVE_PLUGINS.md').read_text(encoding='utf-8')
RUNBOOK = (ROOT / 'docs/tooling/RELEASE_RUNBOOK.md').read_text(encoding='utf-8')
VERSION, SOURCE = '0.1.0-alpha.99', 'c' * 40
OTHER_VERSION = '0.1.0-alpha.100'
REPO = 'jayanez/agent-braid'
INVENTORY, ARCHIVE = f'agent-braid-{VERSION}-files.sha256', f'agent-braid-{VERSION}-source.tar.gz'
CONDITIONS = (f'--repo {REPO} --signer-workflow {REPO}/.github/workflows/plugin-build.yml --source-ref refs/heads/develop '
              f'--source-digest {SOURCE} --deny-self-hosted-runners')

GH = f'''#!/bin/sh
case "$1 $2" in
  "release download") cp "$REMOTE_FILES"/agent-braid-* . ;;
  "attestation verify")
    file=$3; shift 3
    [ "$*" = "$CONDITIONS" ] || {{ echo "other conditions: $*" >&2; exit 1; }}
    grep -q "$(shasum -a 256 "$file" | cut -d ' ' -f 1)" "$ATTESTED" || {{ echo "no attestation for $file" >&2; exit 1; }} ;;
  *) exit 2 ;;
esac
'''
GIT = '#!/bin/sh\nfor last in "$@"; do :; done\ncp -R "$REMOTE_FILES/tag" "$last"\nmkdir "$last/.git"\necho x > "$last/.git/HEAD"\n'


def step(text, name):
    """The commands of a step of the workflow."""
    block = text.split(f'      - name: {name}\n', 1)[1].split('        run: |\n', 1)[1]
    lines = []
    for line in block.splitlines():
        if line and not line.startswith(' ' * 10):
            break
        lines.append(line[10:])
    return '\n'.join(lines)


def shell_block(text, name):
    return text.split(f'<!-- step: {name} -->\n```sh\n', 1)[1].split('```\n', 1)[0]


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.base = Path(directory.name)
        self.remote = self.base / 'remote'
        self.tag = self.remote / 'tag'
        self.pack()
        # What the release and the tag have, as steps 5 and 7 of the runbook make them.
        first = self.base / 'temp/plugin/first'
        shutil.copytree(first / 'build', self.tag)
        shutil.copy(ROOT / 'integrations/plugin-dist/README.md', self.tag / 'README.md')
        shutil.copy(first / INVENTORY, self.remote)
        shutil.copy(first / 'build-source' / ARCHIVE, self.remote)
        self.attested = self.base / 'attested'
        self.attested.write_text(''.join(hashlib.sha256((self.remote / name).read_bytes()).hexdigest() + '\n' for name in (INVENTORY, ARCHIVE)))
        for name, text in (('gh', GH), ('git', GIT)):
            write(self.base / 'bin' / name, text)
            (self.base / 'bin' / name).chmod(0o755)

    def pack(self):
        """Run the step of the workflow that makes the inventory, on a small build."""
        first = self.base / 'temp/plugin/first'
        # As the build writes it. The version of a dependency is not the one of the package.
        _json(first / 'build/plugins/agent-braid/provenance.json', {
            'version': VERSION, 'sourceCommit': SOURCE, 'dependencies': [{'version': OTHER_VERSION, 'wheel': 'x'}], 'wheelContentSha256': 'e' * 64})
        write(first / 'build/plugins/agent-braid/launch', 'launch\n')
        write(first / 'build/plugins/agent-braid/a file', 'with a space in its name\n')
        write(first / 'build/.claude-plugin/marketplace.json', '{}\n')
        write(first / 'build-source' / ARCHIVE, 'source\n')
        listed = subprocess.run('find . -type f -print0 | LC_ALL=C sort -z | xargs -0 shasum -a 256', shell=True, cwd=first / 'build',
                                capture_output=True, check=True).stdout
        (first / 'files.sha256').write_bytes(listed)
        subprocess.run(['bash', '--noprofile', '--norc', '-eo', 'pipefail', '-c', step(WORKFLOW, 'Pack the build')], cwd=ROOT, check=True,
                       env={**os.environ, 'RUNNER_TEMP': str(self.base / 'temp')})

    def check(self, source=SOURCE, version=VERSION):
        """Run the commands of the guide, as a user does, in a new directory."""
        script = shell_block(GUIDE, 'check-release')
        script = re.sub(r'^VERSION=<.*>$', f'VERSION={version}', script, flags=re.M)
        script = re.sub(r'^SOURCE=<.*>$', f'SOURCE={source}', script, flags=re.M)
        self.assertNotIn('=<', script)
        with tempfile.TemporaryDirectory(dir=self.base) as work:
            result = subprocess.run(['bash', '-c', script], cwd=work, capture_output=True, text=True, env={
                **os.environ, 'PATH': f"{self.base / 'bin'}:{os.environ['PATH']}", 'REMOTE_FILES': str(self.remote),
                'ATTESTED': str(self.attested), 'CONDITIONS': CONDITIONS})
        passed = 'the tag is what the workflow attested' in result.stdout.splitlines()
        self.assertEqual(passed, result.returncode == 0, result.stdout + result.stderr)
        return passed, result.stdout + result.stderr

    def test_the_inventory_covers_every_file_of_the_tag_and_the_check_passes(self):
        names = [line.split('  ', 1)[1] for line in (self.remote / INVENTORY).read_text().splitlines()]
        self.assertEqual(sorted(names), sorted('./' + str(path.relative_to(self.tag)) for path in self.tag.rglob('*') if path.is_file()))
        self.assertIn('./README.md', names)
        self.assertEqual(self.check(), (True, ''.join(['the tag is what the workflow attested\n'])))

    def test_a_changed_missing_or_added_file_of_the_tag_fails(self):
        launch, readme = self.tag / 'plugins/agent-braid/launch', self.tag / 'README.md'
        changes = {
            'changed': lambda: launch.write_text('other\n'),
            'changed readme': lambda: readme.write_text(readme.read_text() + ' '),
            'missing': launch.unlink,
            'added': lambda: write(self.tag / 'plugins/other/launch', 'x\n'),
            'added link to a file': lambda: (self.tag / 'link').symlink_to('README.md'),
            'added link to a directory': lambda: (self.tag / 'link').symlink_to('plugins'),
        }
        self.assertTrue(self.check()[0])
        for name, change in changes.items():
            with self.subTest(name):
                shutil.copytree(self.tag, self.base / 'kept')
                change()
                self.assertFalse(self.check()[0])
                shutil.rmtree(self.tag)
                (self.base / 'kept').rename(self.tag)
        self.assertTrue(self.check()[0])

    def test_a_changed_inventory_fails_also_when_it_agrees_with_a_changed_file(self):
        launch, inventory = self.tag / 'plugins/agent-braid/launch', self.remote / INVENTORY
        before = hashlib.sha256(launch.read_bytes()).hexdigest()
        launch.write_text('other\n')
        self.assertIn(before, inventory.read_text())
        inventory.write_text(inventory.read_text().replace(before, hashlib.sha256(launch.read_bytes()).hexdigest()))
        passed, output = self.check()
        self.assertFalse(passed)
        self.assertIn(f'no attestation for {INVENTORY}', output)

    def test_a_changed_source_archive_or_another_commit_fails(self):
        self.assertIn('other conditions', self.check(source='d' * 40)[1])
        write(self.remote / ARCHIVE, 'other\n')
        self.assertIn(f'no attestation for {ARCHIVE}', self.check()[1])

    def test_the_provenance_of_the_tag_must_name_the_attested_commit(self):
        # An inventory that is attested for the commit, of a package that says another one.
        provenance, inventory = self.tag / 'plugins/agent-braid/provenance.json', self.remote / INVENTORY
        before = hashlib.sha256(provenance.read_bytes()).hexdigest()
        provenance.write_text(provenance.read_text().replace(SOURCE, 'd' * 40))
        inventory.write_text(inventory.read_text().replace(before, hashlib.sha256(provenance.read_bytes()).hexdigest()))
        self.attested.write_text(self.attested.read_text() + hashlib.sha256(inventory.read_bytes()).hexdigest() + '\n')
        self.assertFalse(self.check()[0])

    def test_attested_files_of_one_version_under_the_name_of_another_fail(self):
        # Attestations are matched by digest, so the new names of the files change nothing for them.
        for name in (INVENTORY, ARCHIVE):
            (self.remote / name).rename(self.remote / name.replace(VERSION, OTHER_VERSION))
        passed, output = self.check(version=OTHER_VERSION)
        self.assertFalse(passed)
        self.assertNotIn('no attestation', output)
        self.assertNotIn('other conditions', output)

    def test_the_runbook_stops_before_the_tag_with_the_same_conditions(self):
        values = shell_block(RUNBOOK, 'values')
        script = 'set -eu\n' + values[values.index('sums() {'):].split('[ "$(digest', 1)[0]
        script += values[values.index('{ sums "$BUILD"'):].split('python3 -B', 1)[0]
        first = self.base / 'temp/plugin/first'

        def run():
            return subprocess.run(['bash', '-c', script], capture_output=True, text=True, env={
                **os.environ, 'PATH': f"{self.base / 'bin'}:{os.environ['PATH']}", 'ATTESTED': str(self.attested), 'CONDITIONS': CONDITIONS,
                'BUILD': str(first / 'build'), 'CHECKOUT': str(ROOT), 'VERSION': VERSION, 'SOURCE': SOURCE}).returncode
        self.assertEqual(run(), 0)
        for path in (first / 'build/plugins/agent-braid/launch', first / INVENTORY, first / 'build-source' / ARCHIVE):
            with self.subTest(path.name):
                before = path.read_bytes()
                path.write_bytes(before + b'x\n')
                self.assertNotEqual(run(), 0)
                path.write_bytes(before)
        self.assertEqual(run(), 0)
        for name in ('before', 'after'):  # the local and the public tag, with the README.md still in them
            self.assertIn(f'sums "$PUB/{name}" | diff "$INVENTORY" -\ncmp ', RUNBOOK)


class AttestJobTests(unittest.TestCase):
    JOB = WORKFLOW.split('\n  attest:\n', 1)[1]

    def test_it_signs_only_on_develop_after_every_build_and_runs_no_code_of_the_build(self):
        self.assertIn('    needs: build\n', self.JOB)
        self.assertIn("    if: ${{ github.event_name != 'pull_request' && github.ref == 'refs/heads/develop' }}\n", self.JOB)
        self.assertNotIn('pull_request_target', WORKFLOW)
        self.assertEqual(re.findall(r'uses: actions/([a-z-]+)@', self.JOB), ['download-artifact', 'attest'])
        self.assertEqual(re.findall(r'^      - (.*)$', self.JOB, re.M), [
            'name: Take the build of this run', 'name: Unpack it', 'name: Attest the release inventory and the source archive',
            'name: Verify both files, and that a changed copy is refused'])
        # The last step runs in the tests below. This is the only other one with commands.
        self.assertEqual(self.JOB.count(' run: '), 2)
        self.assertEqual(step(self.JOB, 'Unpack it').strip().splitlines(), [
            'mkdir "$RUNNER_TEMP/release"', 'tar -xzf "$RUNNER_TEMP/artifact/agent-braid-plugin.tar.gz" -C "$RUNNER_TEMP/release"'])
        self.assertNotIn('continue-on-error', self.JOB)
        self.assertIn('name: agent-braid-plugin-ubuntu-24.04-${{ matrix.variant }}\n', self.JOB)
        self.assertIn('            ${{ runner.temp }}/release/agent-braid-*-files.sha256\n'
                      '            ${{ runner.temp }}/release/build-source/agent-braid-*-source.tar.gz\n', self.JOB)

    def run_verification(self, gh):
        with tempfile.TemporaryDirectory() as name:
            base = Path(name)
            write(base / 'release' / INVENTORY, 'inventory\n')
            write(base / 'release/build-source' / ARCHIVE, 'source\n')
            write(base / 'attested', ''.join(hashlib.sha256(text).hexdigest() + '\n' for text in (b'inventory\n', b'source\n')))
            write(base / 'bin/gh', gh)
            (base / 'bin/gh').chmod(0o755)
            script = step(WORKFLOW, 'Verify both files, and that a changed copy is refused').replace('${{ matrix.variant }}', 'none')
            result = subprocess.run(['bash', '--noprofile', '--norc', '-eo', 'pipefail', '-c', script], cwd=name, capture_output=True, text=True, env={
                **os.environ, 'PATH': f"{base / 'bin'}:{os.environ['PATH']}", 'RUNNER_TEMP': name, 'GITHUB_REPOSITORY': REPO, 'GITHUB_SHA': SOURCE,
                'GITHUB_STEP_SUMMARY': str(base / 'summary'), 'BUNDLE': 'bundle.json', 'ATTESTED': str(base / 'attested'),
                'CONDITIONS': '--bundle bundle.json ' + CONDITIONS})
            return result.returncode, (base / 'summary').read_text() if (base / 'summary').exists() else ''

    def test_its_own_check_uses_the_published_conditions_and_needs_a_refusal(self):
        status, summary = self.run_verification(GH)
        self.assertEqual(status, 0)
        self.assertEqual([line.split()[-1] for line in summary.splitlines()], [INVENTORY, ARCHIVE])
        self.assertNotEqual(self.run_verification('#!/bin/sh\nexit 0\n')[0], 0)  # accepts everything
        self.assertNotEqual(self.run_verification('#!/bin/sh\nexit 1\n')[0], 0)  # accepts nothing


if __name__ == '__main__':
    unittest.main()
