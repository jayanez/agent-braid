# SPDX-License-Identifier: AGPL-3.0-only
"""The release check of the notices companion (SPEC-094 T015). The builds have stand-ins for the downloads; no host runs."""
import contextlib
import io
import json
from pathlib import Path
import shutil
import tarfile
import tempfile
import unittest
from unittest import mock

from scripts import build_native_plugin
from scripts import check_notices_release as module
from scripts import spec094_measure as measure
from scripts.build_native_plugin import assemble
from tests.test_native_plugin_build import _fake_extract, _fake_run
from tests.test_notify_companion import TABLE

MAIN, COMPANION = 'plugins/agent-braid', 'plugins/agent-braid-notify'
HOOKS, MANIFEST, CATALOG = f'{COMPANION}/hooks/hooks.json', f'{COMPANION}/.claude-plugin/plugin.json', '.claude-plugin/marketplace.json'
REASON = 'No notice is sent because the measurement of the notices did not run.'


def edit(path, change):
    value = json.loads(path.read_text())
    change(value)
    path.write_text(json.dumps(value))


def only_inbox(value):
    for event, groups in value['hooks'].items():
        value['hooks'][event] = [group for group in groups if group['hooks'][0]['command'][-2:] not in ('H1', 'H2')]


class ReleaseCheckTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        scratch = tempfile.TemporaryDirectory()
        cls.addClassCleanup(scratch.cleanup)
        cls.base, cls.builds = Path(scratch.name).resolve(), {}
        for name, options in (('none', {}), ('full', {'include_notices': True})):
            with mock.patch.object(build_native_plugin.subprocess, 'run', _fake_run), \
                    mock.patch.object(build_native_plugin, '_download'), \
                    mock.patch.object(build_native_plugin, 'extract_runtime', _fake_extract), \
                    mock.patch.object(build_native_plugin, 'prepare_bytecode', return_value={'mode': 'fixture'}):
                built = assemble(cls.base / name / 'build', cls.base / 'cache', platforms=['macos-arm64'], allow_dirty=True, **options)
            cls.builds[name] = (Path(built['marketplace']), built['treeSha256'])
        inbox = Path(shutil.copytree(cls.builds['full'][0], cls.base / 'inbox/build', symlinks=True))
        edit(inbox / HOOKS, only_inbox)
        cls.builds['inbox'] = (inbox, build_native_plugin.tree_digest(inbox))

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.directory = Path(directory.name).resolve()
        self.docs = self.directory / 'pilot'
        self.docs.mkdir()
        for name in module.PILOT_TEXTS:
            (self.docs / name).write_text('A text.\n')
        self.notes = self.directory / 'notes.md'
        self.notes.write_text('# Notes\n\n' + REASON.replace('because ', 'because\n') + '\n')

    def copy(self, name):
        shutil.rmtree(self.directory / 'copy', ignore_errors=True)
        return Path(shutil.copytree(self.builds[name][0], self.directory / 'copy', symlinks=True))

    def check(self, package, variant, **options):
        """The exit status, the printed object and the reason."""
        argv = [str(package), '--variant', variant, '--pilot-docs', str(self.docs)]
        for name, value in options.items():
            argv += [f'--{name.replace("_", "-")}', str(value)]
        out, errors = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(errors):
            code = module.main(argv)
        return code, json.loads(out.getvalue() or 'null'), json.loads(errors.getvalue() or 'null')

    def refused(self, code, package, variant, **options):
        status, printed, reason = self.check(package, variant, **options)
        self.assertEqual((status, printed), (64, None), reason)
        self.assertEqual(reason['refused'], code, reason)
        self.assertTrue(reason['detail'])
        return reason['detail']

    def measured(self, package, summary=None, plan=None):
        """The two files of an invented measurement of the plugins of this package, which allows the registration."""
        plugins = {name: measure.tree_digest(package / 'plugins' / name) for name in (measure.MAIN, measure.COMPANION)}
        value = {'registered': measure.REGISTERED, 'protocolSha256': measure.registered(measure.PROTOCOL), 'plugins': plugins, **(plan or {})}
        value['planSha256'] = measure.sealed(value)
        result = {'schema': 'agent-braid-spec094-summary/v1', 'planSha256': value['planSha256'], 'plugins': value['plugins'],
                  'protocolSha256': value['protocolSha256'], 'measurementAllowsRegistration': True, **(summary or {})}
        paths = {'plan': self.directory / 'plan.json', 'summary': self.directory / 'summary.json'}
        paths['plan'].write_text(json.dumps(value))
        paths['summary'].write_text(json.dumps(result))
        return paths

    # -- the variant ---------------------------------------------------------------
    def test_each_variant_passes_under_its_own_name_and_under_no_other(self):
        for found, (package, digest) in self.builds.items():
            options = {'release_notes': self.notes, **(self.measured(package) if found == 'full' else {})}
            for required in ('none', 'inbox', 'full'):
                with self.subTest(found=found, required=required):
                    if found != required:
                        self.assertIn(found, self.refused('variant', package, required, **options))
                        continue
                    code, printed, _ = self.check(package, required, **options)
                    self.assertEqual((code, printed['status'], printed['variant'], printed['treeSha256']), (0, 'passed', found, digest))
                    self.assertTrue(printed['notChecked'])

    def test_the_variant_must_be_named(self):
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as caught:
            module.main([str(self.builds['none'][0])])
        self.assertEqual(caught.exception.code, 2)

    def test_the_archive_of_the_build_workflow_is_read_like_its_directory(self):
        archive = self.directory / 'agent-braid-plugin.tar.gz'
        with tarfile.open(archive, 'w:gz') as stream:
            stream.add(self.builds['inbox'][0], 'build')
            stream.add(self.notes, 'files.sha256')
        code, printed, reason = self.check(archive, 'inbox', release_notes=self.notes)
        self.assertEqual((code, (printed or {}).get('treeSha256')), (0, self.builds['inbox'][1]), reason)
        self.refused('variant', archive, 'full')

    def test_what_is_not_a_build_is_refused(self):
        self.refused('package', self.directory, 'none')
        self.refused('package', self.directory / 'missing', 'none')
        self.refused('package', self.notes, 'none')
        package = self.copy('full')
        (package / HOOKS).write_text('{"hooks": [1]}')
        self.refused('package', package, 'full')

    # -- the closed table, pieces 4 and 5 --------------------------------------------
    def test_the_table_is_the_one_of_the_specification(self):
        """The same rows as in the test of the source, so neither the source nor this script can change alone."""
        expected = [(event, matcher, {'type': 'command', 'command': f'"${{CLAUDE_PLUGIN_ROOT}}"/scripts/notify-hook.sh {handler}', **more})
                    for event, matcher, handler, more in TABLE]
        self.assertEqual(sorted(map(json.dumps, module.TABLE)), sorted(map(json.dumps, expected)))

    def test_a_registration_that_the_table_does_not_have_is_refused(self):
        def group(value, event, index=0):
            return value['hooks'][event][index]
        cases = {
            'one more event': lambda v: v['hooks'].update(SessionStart=v['hooks']['Notification']),
            'one group less': lambda v: v['hooks']['PermissionRequest'].pop(),
            'only H1 less': lambda v: v['hooks']['Stop'].pop(0),
            'only H2 less': lambda v: v['hooks']['PreToolUse'].pop(0),
            'a wider matcher': lambda v: group(v, 'PreToolUse').update(matcher='Bash|Read'),
            'no condition': lambda v: group(v, 'PreToolUse')['hooks'][0].pop('if'),
            'another command': lambda v: group(v, 'Notification')['hooks'][0].update(command='another'),
            'not in the background': lambda v: group(v, 'Stop', 1)['hooks'][0].pop('async'),
            'twice': lambda v: v['hooks']['Stop'].append(v['hooks']['Stop'][0]),
            'another key of a group': lambda v: group(v, 'Stop').update(once=True),
            'another key of the file': lambda v: v.update(description='x'),
        }
        for name, change in cases.items():
            for variant in ('full', 'inbox'):
                with self.subTest(name, variant=variant):
                    package = self.copy('full')
                    edit(package / HOOKS, change)
                    self.refused('registration-table', package, variant, release_notes=self.notes)

    def test_piece_4_is_named_as_the_reason(self):
        for matcher in ('Edit', 'Write|Read', 'NotebookEdit', '^(Edit|x)', '*', '', None):
            for event in ('PreToolUse', 'PostToolUse'):
                with self.subTest(matcher=matcher, event=event):
                    package = self.copy('inbox')
                    added = {'hooks': [{'type': 'command', 'command': 'x'}], **({} if matcher is None else {'matcher': matcher})}
                    value = json.loads((package / HOOKS).read_text())
                    value['hooks'].setdefault(event, []).append(added)
                    (package / HOOKS).write_text(json.dumps(value))
                    self.refused('piece-4', package, 'inbox', release_notes=self.notes)

    def test_piece_5_and_anything_that_adds_a_command_or_a_hook_is_refused(self):
        def write(name):
            def apply(root):
                (root / name).parent.mkdir(parents=True, exist_ok=True)
                (root / name).write_text('{}')
            return apply

        def key(name, component):
            return lambda root: edit(root / name, lambda v: v.update({component: {}}))

        def entry(index):
            return lambda root: edit(root / CATALOG, lambda v: v['plugins'][index].update(hooks={}))

        cases = [('piece-5', write(f'{COMPANION}/commands/braid-gate.md')), ('piece-5', write(f'{COMPANION}/workflows/other.js')),
                 ('piece-5', write(f'{MAIN}/workflows/braid-gate.js')), ('piece-5', write(f'{MAIN}/skills/braid-gate/SKILL.md')),
                 ('main-plugin-hooks', write(f'{MAIN}/hooks/hooks.json')),
                 ('companion-layout', write(f'{COMPANION}/monitors/monitors.json')),
                 *(('manifest-key', key(name, component)) for name in (MANIFEST, f'{MAIN}/.claude-plugin/plugin.json')
                   for component in ('hooks', 'commands', 'experimental')),
                 ('manifest-key', entry(0)), ('manifest-key', entry(1))]
        for number, (code, change) in enumerate(cases):
            with self.subTest(code, number=number):
                package = self.copy('full')
                change(package)
                self.refused(code, package, 'full')

    # -- the labels, the texts -------------------------------------------------------
    def test_every_place_that_a_user_reads_first_says_experimental(self):
        def title(root):
            path = root / COMPANION / 'README.md'
            path.write_text(path.read_text().replace(' (experimental)', '', 1))
        for name, change in (('manifest', lambda root: edit(root / MANIFEST, lambda v: v.update(description='Notices.'))),
                             ('catalog', lambda root: edit(root / CATALOG, lambda v: v['plugins'][1].update(description='Notices.'))),
                             ('README', title)):
            for variant in ('inbox', 'full'):
                with self.subTest(name, variant=variant):
                    package = self.copy(variant)
                    change(package)
                    self.assertIn(name, self.refused('experimental-label', package, variant, release_notes=self.notes))

    def test_a_pilot_text_names_the_option_only_when_the_catalog_has_the_companion(self):
        for name in module.PILOT_TEXTS:
            with self.subTest(name):
                text = (self.docs / name).read_text()
                (self.docs / name).write_text('Run install.sh --with-notices.')
                self.assertIn(name, self.refused('pilot-guide', self.builds['none'][0], 'none'))
                self.assertEqual(self.check(self.builds['inbox'][0], 'inbox', release_notes=self.notes)[0], 0)
                (self.docs / name).write_text(text)
        self.notes.write_text('With --with-notices.')
        self.refused('pilot-guide', self.builds['none'][0], 'none', release_notes=self.notes)
        (self.docs / 'GUIDE.md').unlink()
        self.refused('pilot-guide', self.builds['none'][0], 'none')

    def test_the_catalog_and_the_directories_name_the_same_plugins(self):
        package = self.copy('full')
        edit(package / CATALOG, lambda v: v['plugins'].pop())
        self.refused('catalog', package, 'full')
        package = self.copy('none')
        edit(package / CATALOG, lambda v: v['plugins'].append({'name': 'agent-braid-notify'}))
        self.refused('catalog', package, 'none')

    def test_the_inbox_variant_needs_release_notes_that_say_why_no_notice_is_sent(self):
        package = self.builds['inbox'][0]
        self.refused('release-notes', package, 'inbox')
        self.refused('release-notes', package, 'inbox', release_notes=self.directory / 'missing')
        for text in ('The companion sends no notice.', 'No notice is sent.', 'No notice is sent because', 'No notice is sent because ...'):
            with self.subTest(text):
                self.notes.write_text(text)
                self.assertIn('No notice is sent because', self.refused('release-notes', package, 'inbox', release_notes=self.notes))

    # -- the measurement -------------------------------------------------------------
    def test_the_full_variant_needs_the_plan_and_a_summary_that_allows_it(self):
        package = self.builds['full'][0]
        paths = self.measured(package)
        self.refused('measurement', package, 'full')
        self.refused('measurement', package, 'full', plan=paths['plan'])
        self.refused('measurement', package, 'full', summary=paths['summary'])
        for name, summary in {'not allowed': {'measurementAllowsRegistration': False}, 'not said': {'measurementAllowsRegistration': 'yes'},
                              'of another plan': {'planSha256': '0' * 64}, 'of another protocol': {'protocolSha256': '0' * 64},
                              'of other plugins': {'plugins': {}}, 'no summary': {'schema': 'x'}}.items():
            with self.subTest(name):
                self.refused('measurement', package, 'full', **self.measured(package, summary))
        paths = self.measured(package)
        edit(paths['plan'], lambda v: v['plugins'].update({'agent-braid': '0' * 64}))
        self.assertIn('seal', self.refused('measurement', package, 'full', **paths))
        for plan in ({'protocolSha256': '0' * 64}, {'registered': {}}):
            with self.subTest(plan=plan):
                self.refused('measurement', package, 'full', **self.measured(package, plan=plan))

    def test_one_byte_in_either_plugin_makes_it_another_build_than_the_measured_one(self):
        for name in (MAIN, COMPANION):
            with self.subTest(name):
                package = self.copy('full')
                paths = self.measured(package)
                with (package / name / 'README.md').open('a') as stream:
                    stream.write('\n')
                self.assertIn(Path(name).name, self.refused('measured-build', package, 'full', **paths))


if __name__ == '__main__':
    unittest.main()
