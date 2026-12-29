# SPDX-License-Identifier: AGPL-3.0-only
"""The release check of the notices companion (SPEC-094 T015). The builds have stand-ins for the downloads; no host runs."""
import contextlib
import io
import json
from pathlib import Path
import shutil
import tarfile
import tempfile
from types import SimpleNamespace
import unittest
from unittest import mock

from scripts import build_native_plugin
from scripts import check_notices_release as module
from scripts import qualify_beta_candidate as qualify
from scripts import spec094_measure as measure
from scripts.beta_session_ledger import Ledger
from scripts.build_native_plugin import assemble
from tests.test_native_plugin_build import _fake_extract, _fake_run
from tests.test_notify_companion import TABLE
from tests.test_spec094_measure import outcome_row

MAIN, COMPANION = 'plugins/agent-braid', 'plugins/agent-braid-notify'
HOOKS, MANIFEST, CATALOG = f'{COMPANION}/hooks/hooks.json', f'{COMPANION}/.claude-plugin/plugin.json', '.claude-plugin/marketplace.json'
TEXTS = ('GUIDE.md', 'EXAMPLES.md', 'ADMIN_GUIDE.md')  # not taken from the script, which could lose one
REASON = 'No notice is sent because the measurement of the notices did not run.'


def edit(path, change):
    value = json.loads(path.read_text())
    change(value)
    path.write_text(json.dumps(value))


class ReleaseCheckTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        scratch = tempfile.TemporaryDirectory()
        cls.addClassCleanup(scratch.cleanup)
        cls.base, cls.builds = Path(scratch.name).resolve(), {}
        for name, options in (('none', {}), ('inbox', {'include_notices': 'inbox'}), ('full', {'include_notices': True})):
            with mock.patch.object(build_native_plugin.subprocess, 'run', _fake_run), \
                    mock.patch.object(build_native_plugin, '_download'), \
                    mock.patch.object(build_native_plugin, 'extract_runtime', _fake_extract), \
                    mock.patch.object(build_native_plugin, 'prepare_bytecode', return_value={'mode': 'fixture'}):
                built = assemble(cls.base / name / 'build', cls.base / 'cache', platforms=['macos-arm64'], allow_dirty=True, **options)
            cls.builds[name] = (Path(built['marketplace']), built['treeSha256'])
        # The measurement has its ledger in the place of the real one, and its own home and protocol, as in the tests of the launcher.
        cls.ledger = Ledger(cls.base / 'ledger.jsonl')
        cls.ledger.init()
        first = {'rows': 1, 'sha256': measure.sha256(cls.ledger.path.read_bytes())}
        protocol = cls.base / 'protocol.md'
        protocol.write_text(measure.PROTOCOL.read_text().replace(json.dumps(measure.REGISTERED['ledgerStart']), json.dumps(first)))
        (cls.base / 'home').mkdir()
        for patch in (mock.patch.dict(measure.REGISTERED, {'ledgerStart': first}), mock.patch.object(measure, 'PROTOCOL', protocol),
                      mock.patch.object(measure, 'user_home', return_value=cls.base / 'home'),
                      mock.patch.object(measure, 'temporary', return_value=[])):  # the directories of a test are temporary
            patch.start()
            cls.addClassCleanup(patch.stop)
        cls.sessions = [cls.session() for _ in range(1 + sum(measure.REGISTERED['arms'].values()))]
        cls.measurement = cls.measure('measurement')

    @classmethod
    def session(cls):
        entry = cls.ledger.reserve(measure.HOST, measure.PURPOSE, 'subscription', '0', env={})
        cls.ledger.settle(entry, None, 'completed')
        return entry

    @classmethod
    def measure(cls, name, change=None, **plan):
        """An invented measurement of the plugins of the full build, in the files and by the functions of the launcher. Every session
        shows what allows the registration, except where `change` has another outcome for a case."""
        work = measure.fresh(cls.base / name)
        cases = measure.generate_cases(measure.REGISTERED['seed'], measure.REGISTERED['arms'])
        (work / 'preflight.json').write_text(json.dumps({'ledger': cls.sessions[0]}))
        value = {'registered': measure.REGISTERED, 'protocolSha256': measure.registered(measure.PROTOCOL),
                 'launcherSha256': measure.launcher(), 'preflightSha256': measure.file_hash(work / 'preflight.json'),
                 'host': {'executableSha256': 'e', 'version': '9'}, 'cases': cases, 'order': [case['id'] for case in cases],
                 'plugins': {path.name: measure.tree_digest(path) for path in (cls.builds['full'][0] / 'plugins').iterdir()}, **plan}
        value['planSha256'] = measure.sealed(value)
        (work / 'plan.json').write_text(json.dumps(value))
        with mock.patch.object(measure.os, 'fsync'):
            for case, entry in zip(cases, cls.sessions[1:], strict=True):
                for row in ({'row': 'started', 'case': case['id'], 'attempt': 1, 'ledger': entry},
                            outcome_row(case, **(change or {}).get(case['id'], {}))):
                    measure.append_result(work / 'results.jsonl', value, row)
        return work

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.directory = Path(directory.name).resolve()
        self.docs = self.directory / 'pilot'
        self.docs.mkdir()
        for name in TEXTS:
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

    def measured(self, work=None):
        return {'measurement': work or self.measurement, 'ledger': self.ledger.path}

    def remeasured(self, change):
        """The measurement again, at its own path in this test, after a change of its files."""
        shutil.rmtree(self.directory / 'work', ignore_errors=True)
        work = Path(shutil.copytree(self.measurement, self.directory / 'work'))
        (work / measure.MARK).write_bytes(measure._mark(work))
        change(work)
        return self.measured(work)

    # -- the variant ---------------------------------------------------------------
    def test_each_variant_passes_under_its_own_name_and_under_no_other(self):
        for found, (package, digest) in self.builds.items():
            options = {'release_notes': self.notes, **(self.measured() if found == 'full' else {})}
            for required in ('none', 'inbox', 'full'):
                with self.subTest(found=found, required=required):
                    if found != required:
                        self.assertIn(found, self.refused('variant', package, required, **options))
                        continue
                    code, printed, _ = self.check(package, required, **options)
                    self.assertEqual((code, printed['status'], printed['variant'], printed['treeSha256']), (0, 'passed', found, digest))
                    self.assertTrue(printed['notChecked'])

    def test_the_qualification_reads_the_variant_from_the_build(self):
        def checked(package, digest):
            version = qualify.read_json(package / MAIN / 'provenance.json')['version']
            with mock.patch.object(qualify, 'need'), mock.patch.object(qualify, 'file_hash'):  # a fixture has no runtime
                return qualify.check_build(package, digest, version, 'macos-arm64', source_archive=Path('archive'))['variant']

        for found, (package, digest) in self.builds.items():
            with self.subTest(found):
                self.assertEqual(checked(package, digest), found)
        package = self.copy('full')
        edit(package / HOOKS, lambda value: value['hooks'].popitem())
        with self.assertRaises(module.Refused):
            checked(package, '')

    def test_the_variant_must_be_named(self):
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as caught:
            module.main([str(self.builds['none'][0])])
        self.assertEqual(caught.exception.code, 2)

    def test_the_archive_of_the_build_workflow_is_read_like_its_directory(self):
        archive = self.directory / 'agent-braid-plugin.tar.gz'
        with tarfile.open(archive, 'w:gz') as stream:
            stream.add(self.builds['inbox'][0], 'build')
            stream.add(self.notes, 'build-source/agent-braid-source.tar.gz')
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
        for name in TEXTS:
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

    def test_the_catalog_sends_the_host_to_the_directories_that_are_checked(self):
        """The host installs what the catalog names, so a check of `plugins/` says nothing about another place."""
        def entry(name, source):
            def apply(value):
                next(x for x in value['plugins'] if x['name'] == Path(name).name)['source'] = source
            return apply
        cases = (('inbox', entry(COMPANION, './evil')), ('inbox', entry(COMPANION, f'./{MAIN}')), ('inbox', entry(COMPANION, f'{COMPANION}/')),
                 ('none', entry(MAIN, {'source': 'github', 'repo': 'other/thing'})), ('none', lambda v: v['plugins'][0].pop('source')),
                 ('none', lambda v: v.update(metadata={'pluginRoot': './other'})), ('none', lambda v: v.pop('owner')))
        for number, (variant, change) in enumerate(cases):
            with self.subTest(number=number):
                package = self.copy(variant)
                edit(package / CATALOG, change)
                self.refused('catalog', package, variant, release_notes=self.notes)

    def test_nothing_stands_beside_the_plugins_of_the_catalog(self):
        for name, make in (('directory', lambda path: (path / 'hooks').mkdir(parents=True)), ('file', lambda path: path.write_text('')),
                           ('link', lambda path: path.symlink_to('agent-braid'))):
            with self.subTest(name):
                package = self.copy('none')
                make(package / 'plugins/other')
                self.assertIn('other', self.refused('catalog', package, 'none'))
        package = self.copy('inbox')
        (package / COMPANION).rename(package / 'elsewhere')
        (package / COMPANION).symlink_to('../elsewhere')
        self.refused('catalog', package, 'inbox', release_notes=self.notes)

    def test_a_symbolic_link_counts_as_a_file(self):
        for name, code in (('hooks', 'main-plugin-hooks'), ('commands', 'piece-5'), ('workflows', 'piece-5'), ('skills/braid-gate', 'piece-5')):
            with self.subTest(name):
                package = self.copy('none')
                (package / MAIN / name).symlink_to(package / MAIN / 'assets')
                self.refused(code, package, 'none')

    def test_the_inbox_variant_needs_release_notes_that_say_why_no_notice_is_sent(self):
        package = self.builds['inbox'][0]
        self.refused('release-notes', package, 'inbox')
        self.refused('release-notes', package, 'inbox', release_notes=self.directory / 'missing')
        for text in ('The companion sends no notice.', 'No notice is sent.', 'No notice is sent because', 'No notice is sent because ...',
                     'It is not true that No notice is sent because of anything.', 'No notice is sent because\n\nAnother paragraph.'):
            with self.subTest(text):
                self.notes.write_text(text)
                self.assertIn('No notice is sent because', self.refused('release-notes', package, 'inbox', release_notes=self.notes))

    # -- the measurement -------------------------------------------------------------
    def test_the_full_variant_needs_the_directory_of_the_measurement_and_its_ledger(self):
        package = self.builds['full'][0]
        self.assertEqual(self.check(package, 'full', **self.measured())[0], 0)
        self.refused('measurement', package, 'full')
        for name, value in self.measured().items():
            self.assertIn('--ledger', self.refused('measurement', package, 'full', **{name: value}))
        self.refused('work-directory', package, 'full', **self.measured(self.directory / 'none'))
        self.refused('ledger', package, 'full', measurement=self.measurement, ledger=self.directory / 'none')
        self.refused('ledger', package, 'full', measurement=self.measurement, ledger=module.ROOT / 'none')

    def test_the_answer_is_computed_and_no_file_is_believed(self):
        """A summary that says yes stands beside each of these; what the sessions showed says no, or cannot be trusted."""
        def yes(work):
            (work / 'summary.json').write_text(json.dumps({'schema': 'agent-braid-spec094-summary/v1', 'complete': True,
                                                           'measurementAllowsRegistration': True}))

        def rows(change):
            def apply(work):
                lines = (work / 'results.jsonl').read_text().splitlines()
                (work / 'results.jsonl').write_text('\n'.join(change(lines)) + '\n')
            return apply

        cases = {
            'one line edited': ('results-changed', rows(lambda x: [x[0], x[1].replace('"attempt":1', '"attempt":2'), *x[2:]])),
            'one line less': ('results-changed', rows(lambda x: [*x[:4], *x[5:]])),
            'the last outcome less': ('measurement', rows(lambda x: x[:-1])),
            'no results': ('measurement', lambda work: (work / 'results.jsonl').unlink()),
            'a stop': ('measurement', lambda work: (work / measure.STOPPED).write_text('a reason')),
            'an edited plan': ('plan-changed', lambda work: edit(work / 'plan.json', lambda v: v['plugins'].update({'agent-braid': '0' * 64}))),
            'another preflight': ('preflight-changed', lambda work: edit(work / 'preflight.json', lambda v: v.update(ok=True))),
        }
        package = self.builds['full'][0]
        for name, (code, change) in cases.items():
            with self.subTest(name):
                self.refused(code, package, 'full', **self.remeasured(lambda work: (yes(work), change(work))))  # noqa: B023
        self.refused('work-directory', package, 'full', **self.measured(shutil.copytree(self.measurement, self.directory / 'copied')))

    def test_a_measurement_whose_sessions_do_not_allow_it_is_refused(self):
        package = self.builds['full'][0]
        for number, change in enumerate(({'A07': {'detected': False, 'notices': 0}}, {'C02': {'notices': 1}}, {'W03': {'scored': False}})):
            with self.subTest(change=change):
                self.assertIn('allow', self.refused('measurement', package, 'full', **self.measured(self.measure(f'no-{number}', change))))
        with self.subTest('rows without their figures'):
            work = self.measure('no-figures', {'A07': {'detected': None}})
            self.refused('measurement', package, 'full', **self.measured(work))
        for name, plan, code in (('protocol', {'protocolSha256': '0' * 64}, 'protocol-changed'),
                                 ('launcher', {'launcherSha256': '0' * 64}, 'launcher-changed'), ('parameters', {'registered': {}}, 'plan-changed')):
            with self.subTest(name):
                self.refused(code, package, 'full', **self.measured(self.measure(f'other-{name}', **plan)))

    def test_a_session_of_the_ledger_that_the_measurement_does_not_have_is_refused(self):
        files = {path: path.read_bytes() for path in (self.ledger.path, self.ledger.lock_path)}
        self.addCleanup(lambda: [path.write_bytes(data) for path, data in files.items()])
        self.session()
        self.refused('measurement', self.builds['full'][0], 'full', **self.measured())

    def test_the_check_changes_nothing_in_the_measurement(self):
        files = [self.ledger.path, self.ledger.lock_path, *(path for path in self.measurement.rglob('*') if path.is_file())]
        before = [(path, path.read_bytes(), path.stat().st_mtime_ns) for path in files]
        self.check(self.builds['full'][0], 'full', **self.measured())
        self.assertEqual([(path, path.read_bytes(), path.stat().st_mtime_ns) for path in files], before)
        self.assertEqual(sorted(path for path in self.measurement.rglob('*') if path.is_file()), sorted(files[2:]))

    def test_one_byte_in_either_plugin_makes_it_another_build_than_the_measured_one(self):
        for name in (MAIN, COMPANION):
            with self.subTest(name):
                package = self.copy('full')
                with (package / name / 'README.md').open('a') as stream:
                    stream.write('\n')
                self.assertIn(Path(name).name, self.refused('measured-build', package, 'full', **self.measured()))


if __name__ == '__main__':
    unittest.main()
