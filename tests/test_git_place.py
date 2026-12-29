# SPDX-License-Identifier: AGPL-3.0-only
"""`git_place.place`: the kinds of checkout that Git itself links in both directions, and the ones it does not."""
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from agent_braid import git_place
from agent_braid.git_place import Elsewhere, place


def git(*argv):
    env = {key: value for key, value in os.environ.items() if not key.startswith('GIT_')}
    env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM='1')
    return subprocess.run(['git', '-c', 'user.name=T', '-c', 'user.email=t@example.invalid',
                           '-c', 'protocol.file.allow=always', *map(str, argv)],
                          check=True, capture_output=True, env=env).stdout.decode().strip()


class PlaceTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.base = Path(temporary.name).resolve()
        self.repo = self.repository('repo')
        self.private = self.repository('private')

    def repository(self, name, *options):
        path = self.base / name
        git('init', '-q', '-b', 'main', *options, path)
        git('-C', path, 'commit', '-q', '--allow-empty', '-m', 'first')
        return path

    def pointer(self, target, name='pointer'):
        path = self.base / name
        path.mkdir()
        (path / '.git').write_text(f'gitdir: {target}\n')
        return path

    def refused(self, root, reason, **options):
        with self.assertRaisesRegex(Elsewhere, reason) as caught:
            place(root, **options)
        self.assertNotIn(str(self.base), str(caught.exception))

    def held(self, root=None):
        root = root or self.repo
        return git_place.Held(root, lambda: place(root, configured=True))

    def test_an_exchange_that_was_undone_is_seen(self):
        linked = self.base / 'linked'
        git('-C', self.repo, 'worktree', 'add', '-q', '--detach', linked)
        away, foreign = self.base / 'away', self.private / '.git'

        def by_a_link(path):
            path.rename(away), path.symlink_to(foreign), path.unlink(), away.rename(path)

        def by_a_file(path):
            path.rename(away), path.write_text(f'gitdir: {foreign}\n'), path.unlink(), away.rename(path)
        cases = [(self.repo, self.repo / '.git', how) for how in (by_a_link, by_a_file)]
        cases += [(linked, linked / '.git', by_a_link), (linked, self.repo / '.git', by_a_link), (self.repo, self.repo, by_a_link),
                  (linked, self.repo / '.git' / 'worktrees' / 'linked', by_a_link), (linked, linked, by_a_link)]
        for root, path, how in cases:
            with self.subTest(root=root.name, path=path.name, how=how.__name__):
                held, was = self.held(root), path.lstat().st_ino
                held.check()
                how(path)
                self.assertEqual((path.lstat().st_ino, place(root)), (was, held.found))  # nothing is left of it
                with self.assertRaisesRegex(Elsewhere, 'may have been exchanged') as caught:
                    held.check()
                self.assertNotIn(str(self.base), str(caught.exception))
                self.held(root).check()

    def test_an_exchange_that_stays_is_seen(self):
        held = self.held()
        (self.repo / '.git').rename(self.base / 'away')
        with self.assertRaises(Elsewhere):
            held.check()
        (self.repo / '.git').symlink_to(self.private / '.git')
        with self.assertRaises(Elsewhere):
            held.check()

    def test_an_exchange_of_the_checkout_that_a_new_file_follows_is_seen(self):
        """The new file sets the times of the checkout once more; the directory that holds the checkout still shows it."""
        linked = self.base / 'linked'
        git('-C', self.repo, 'worktree', 'add', '-q', '--detach', linked)
        for root, path in ((self.repo, self.repo), (linked, linked), (linked, self.repo)):
            with self.subTest(root=root.name, path=path.name):
                held = self.held(root)
                path.rename(self.base / 'away')
                (self.base / 'away').rename(path)
                (path / f'after-{root.name}').write_text('new')
                with self.assertRaisesRegex(Elsewhere, 'may have been exchanged'):
                    held.check()

    def test_the_times_are_taken_anew_only_while_every_entry_is_the_one_it_was(self):
        def write():
            (self.repo / 'new.txt').write_text('new')
            (self.base / 'beside').mkdir()
        held = self.held()
        write()
        with self.assertRaises(git_place.Unsettled):
            held.check()
        held.renew()
        held.check()
        (self.repo / 'new.txt').unlink(), (self.base / 'beside').rmdir()
        with self.assertRaises(git_place.Unsettled):  # the second time is checked as the first one
            held.check()
        # Another checkout of the same form is in the place, which `place` alone does not tell.
        self.repo.rename(self.base / 'away')
        shutil.copytree(self.base / 'away', self.repo, symlinks=True)
        self.assertEqual(place(self.repo), held.found)
        for look in (held.check, held.renew):
            with self.subTest(look=look.__name__), self.assertRaises(Elsewhere) as caught:
                look()
            self.assertNotIsInstance(caught.exception, git_place.Unsettled)

    def test_ordinary_work_is_no_exchange(self):
        linked = self.base / 'linked'
        git('-C', self.repo, 'worktree', 'add', '-q', '--detach', linked)
        held = [self.held(self.repo), self.held(linked)]
        for root in (self.repo, linked):
            git('-C', root, 'commit', '-q', '--allow-empty', '-m', 'more')
        git('-C', self.repo, 'branch', 'other')
        git('-C', self.repo, 'pack-refs', '--all')
        (self.base / 'beside').mkdir()
        for each in held:
            each.check()
        # A new worktree of the repository changes the directory of the worktrees and `.git` above it: no checkout is there.
        held = self.held(linked)
        git('-C', self.repo, 'worktree', 'add', '-q', '--detach', self.base / 'another')
        held.check()
        held = self.held(self.repo)
        (self.repo / 'new.txt').write_text('new')
        held.check()
        # Both at once cannot be told from an exchange that was undone.
        git('-C', self.repo, 'add', 'new.txt')
        with self.assertRaisesRegex(Elsewhere, 'ask again'):
            held.check()

    def test_a_checkout_with_its_own_git_directory(self):
        self.assertEqual(place(self.repo), ('own', self.repo / '.git'))

    def configure(self, root, text, name='config'):
        with (root / '.git' / name).open('a') as stream:
            stream.write(text)

    def test_a_configuration_that_reads_the_refs_of_another_place_is_refused(self):
        for number, line in enumerate(('refStorage = files://{}', 'REFSTORAGE="reftable://{}"', 'refstorage = \\\nfiles://{}',
                                       'refstorage', 'refStorage = files\nrefStorage = files://{}')):
            for header in ('[extensions]\n\t', '[extensions] '):
                with self.subTest(line=line, header=header):
                    root = self.repository(f'refs-{number}-{len(header)}{header.endswith(" ")}')
                    linked = self.base / f'{root.name}-linked'
                    git('-C', root, 'worktree', 'add', '-q', '--detach', linked)
                    self.configure(root, header + line.format(self.private / '.git') + '\n')
                    self.refused(root, 'reads the refs of another place')
                    self.refused(linked, 'reads the refs of another place', configured=True)
                    # Without the option nothing of the place that a `.git` file names is opened, so the caller asks.
                    kind, shared = place(linked)
                    self.assertEqual(kind, 'worktree')
                    with self.assertRaisesRegex(Elsewhere, 'reads the refs of another place'):
                        git_place.own_refs(shared)

    def ask(self, root):
        """What `git` answers in `root`, as a caller asks it; empty when it fails."""
        try:
            return (git('-C', root, *git_place.QUESTION) + '\n').encode()
        except subprocess.CalledProcessError:
            return b''

    def confirmed(self, root):
        kind, where = place(root, configured=True)
        git_place.confirm(root, where, self.ask(root))
        return kind

    def test_git_confirms_every_accepted_kind(self):
        linked, module = self.base / 'linked', self.repo / 'module'
        git('-C', self.repo, 'worktree', 'add', '-q', '--detach', linked)
        git('-C', self.repo, 'submodule', '--quiet', 'add', self.private, 'module')
        beside, bare, one = self.base / 'beside', self.base / 'bare.git', self.base / 'one'
        git('-C', module, 'worktree', 'add', '-q', '--detach', beside)
        git('clone', '-q', '--bare', self.repo, bare)
        git('-C', bare, 'worktree', 'add', '-q', '--detach', one)
        self.assertEqual([self.confirmed(root) for root in (self.repo, linked, module, beside, one)],
                         ['own', 'worktree', 'configured', 'worktree', 'worktree'])
        for value in (self.repo, '..', f'{self.repo}/'):
            git('-C', self.repo, 'config', 'core.worktree', value)
            self.assertEqual(self.confirmed(self.repo), 'own')
        broken = self.repository('line\nend')
        self.assertEqual(self.confirmed(broken), 'own')
        git('-C', module, 'sparse-checkout', 'set', 'x')  # Git moves core.worktree to config.worktree
        self.assertEqual(self.confirmed(module), 'configured')

    def test_git_that_reads_another_place_than_the_files_show_is_refused(self):
        def refused(root):
            kind, where = place(root, configured=True)
            with self.assertRaisesRegex(Elsewhere, 'Git reads another working tree') as caught:
                git_place.confirm(root, where, self.ask(root))
            self.assertNotIn(str(self.base), str(caught.exception))
        for number, (name, text) in enumerate((
                ('config', '[core]\n\tworktree = {}\n'), ('config', '[core] worktree = {}\n'),
                ('config', '[core]\n\tworktree = \\\n{}\n'), ('config.worktree', '[core]\n\tworktree = {}\n'))):
            with self.subTest(name=name, text=text):
                root = self.repository(f'tree-{number}')
                git('-C', root, 'config', 'extensions.worktreeConfig', 'true')
                self.configure(root, text.format(self.private), name)
                refused(root)
        # A blank that Git keeps in the value: the name of a directory inside `.git`, which can be a link.
        root = self.repository('blank')
        (root / '.git' / ' ..').symlink_to(self.private)
        self.configure(root, '[core]\n\tworktree = " .."\n')
        refused(root)
        # Git does not take this for a Git directory, and goes on to the repository above.
        inside = self.private / 'inside'
        (inside / '.git').mkdir(parents=True)
        refused(inside)
        kind, where = place(self.repo)
        (self.repo / 'file').touch()
        for answer in (b'', b'\n\n', f'{self.repo}/file/x\n.git\n'.encode(), f'{self.repo}\n\n'.encode(), f'{self.repo}\n'.encode(), f'{self.repo}\n.git\nmore\n'.encode(),
                       f'{self.repo}\n{self.private}/.git\n'.encode(), f'{self.private}\n{where}\n'.encode()):
            with self.subTest(answer), self.assertRaises(Elsewhere):
                git_place.confirm(self.repo, where, answer)

    def test_a_git_directory_that_names_the_root_but_shares_another_repository_is_refused(self):
        """Git reads the configuration, the refs and the objects from the place that `commondir` names."""
        data = self.base / 'data'
        apart = self.repository('apart', f'--separate-git-dir={data}')
        git('-C', apart, 'config', 'core.worktree', apart)
        self.assertEqual(self.confirmed(apart), 'configured')
        (data / 'commondir').write_text(f'{self.private}/.git\n')
        self.refused(apart, 'does not name it back', configured=True)
        (data / 'commondir').unlink()
        with (data / 'config').open('a') as stream:
            stream.write(f'[extensions] refStorage = files://{self.private}/.git\n')
        self.refused(apart, 'reads the refs of another place', configured=True)

    def test_a_table_of_refs_that_names_another_place_is_refused(self):
        tables = self.repo / '.git' / 'reftable' / 'tables.list'
        tables.parent.mkdir()
        tables.write_text('0x000000000001-0x000000000002-abcdef01.ref\n')
        self.assertEqual(place(self.repo)[0], 'own')
        tables.write_text('0x000000000001-0x000000000002-abcdef01.ref\n../../../private/.git/reftable/x.ref\n')
        self.refused(self.repo, 'reads the refs of another place .reftable/tables.list')
        # The same for the refs of one linked worktree, which are in its entry.
        tables.unlink()
        linked = self.base / 'linked'
        git('-C', self.repo, 'worktree', 'add', '-q', '--detach', linked)
        entry = self.repo / '.git' / 'worktrees' / 'linked' / 'reftable'
        entry.mkdir()
        (entry / 'tables.list').write_text('../../../../../private/.git/reftable/x.ref\n')
        self.refused(linked, 'reads the refs of another place', configured=True)
        with self.assertRaisesRegex(Elsewhere, 'reads the refs of another place'):
            git_place.own_refs(place(linked)[1])

    def test_links_to_the_logs_the_worktrees_or_another_head_are_refused(self):
        other = self.private / '.git'
        git('-C', self.private, 'worktree', 'add', '-q', '--detach', self.base / 'theirs')
        for number, (name, target) in enumerate((('logs', other / 'logs'), ('worktrees', other / 'worktrees'),
                                                 ('ORIG_HEAD', other / 'refs' / 'heads' / 'main'),
                                                 ('orig_head', other / 'refs' / 'heads' / 'main'),
                                                 ('AUTO_MERGE', other / 'refs' / 'heads' / 'main'),
                                                 ('FOO', self.base / 'nowhere'),
                                                 ('logs/HEAD', other / 'logs' / 'HEAD'))):
            with self.subTest(name):
                root = self.repository(f'linked-{number}')
                path = root / '.git' / name
                if path.is_dir():
                    shutil.rmtree(path)
                path.unlink(missing_ok=True)
                path.symlink_to(target)
                self.refused(root, 'links to the Git data of another place')
        # The entry of one linked worktree can hold such a link too, and any revision can name that entry.
        git('-C', self.repo, 'worktree', 'add', '-q', '--detach', self.base / 'mine')
        head = self.repo / '.git' / 'worktrees' / 'mine' / 'HEAD'
        head.unlink()
        head.symlink_to(other / 'HEAD')
        self.refused(self.repo, 'links to the Git data of another place')
        # And an entry can be a link itself.
        head.unlink()
        head.write_text('ref: refs/heads/main\n')
        self.assertEqual(place(self.repo)[0], 'own')
        (self.repo / '.git' / 'worktrees' / 'x').symlink_to(other / 'worktrees' / 'theirs')
        self.refused(self.repo, 'links to the Git data of another place')

    def test_shared_hooks_of_a_submodule_in_a_linked_worktree_are_accepted(self):
        template, linked = self.base / 'template', self.base / 'linked'
        (template / 'hooks').mkdir(parents=True)
        (template / 'hooks' / 'pre-commit').symlink_to(self.base / 'shared-hook')
        git('-C', self.repo, 'submodule', '--quiet', 'add', self.private, 'module')
        git('-C', self.repo, 'commit', '-q', '-m', 'module')
        git('-C', self.repo, 'worktree', 'add', '-q', '--detach', linked)
        git('-c', f'init.templateDir={template}', '-C', linked, 'submodule', '--quiet', 'update', '--init')
        entry = self.repo / '.git' / 'worktrees' / 'linked'
        self.assertTrue((entry / 'modules' / 'module' / 'hooks' / 'pre-commit').is_symlink())
        (entry / 'git-crypt').symlink_to(self.base)  # what users of git-crypt do by hand
        self.assertEqual([self.confirmed(root) for root in (self.repo, linked, linked / 'module')],
                         ['own', 'worktree', 'configured'])

    def test_the_proof_follows_no_link_and_a_list_that_cannot_be_read_refuses(self):
        data = self.base / 'data'
        apart = self.repository('apart', f'--separate-git-dir={data}')
        git('-C', apart, 'config', 'core.worktree', apart)
        (data / 'config').rename(self.base / 'moved')
        (data / 'config').symlink_to(self.base / 'moved')
        self.refused(apart, 'cannot be read as the link of a checkout', configured=True)
        (self.repo / '.git' / 'reftable' / 'tables.list').mkdir(parents=True)
        self.refused(self.repo, 'list of its tables of refs cannot be read')

    def test_a_submodule_configuration_that_is_not_utf_8_is_read(self):
        git('-C', self.repo, 'submodule', '--quiet', 'add', self.private, 'module')
        with (self.repo / '.git' / 'modules' / 'module' / 'config').open('ab') as stream:
            stream.write(b'[user]\n\tname = Jos\xe9\n')
        self.assertEqual(place(self.repo / 'module', configured=True)[0], 'configured')

    def test_an_ordinary_configuration_is_accepted(self):
        self.configure(self.repo, '[extensions]\n\trefStorage = files ; the default\n[branch "refstorage"]\n\tremote = o\n'
                                  '[user]\n\tname = \xe9\n' + '#' * 300_000 + '\n')
        with (self.repo / '.git' / 'config').open('ab') as stream:
            stream.write(b'# not UTF-8: \xff\n')
        self.assertEqual(place(self.repo)[0], 'own')
        with mock.patch.object(git_place, 'MAX_CONFIG', 1000):
            self.refused(self.repo, 'configuration of its Git directory cannot be read')
        # A linked configuration file is read as Git reads it, so what it says counts too.
        config, elsewhere = self.repo / '.git' / 'config', self.base / 'shared-config'
        config.rename(elsewhere)
        config.symlink_to(elsewhere)
        self.assertEqual(place(self.repo)[0], 'own')
        with elsewhere.open('a') as stream:
            stream.write(f'[extensions] refStorage = files://{self.private}/.git\n')
        self.refused(self.repo, 'reads the refs of another place')
        config.unlink()
        os.mkfifo(config)
        self.refused(self.repo, 'configuration of its Git directory cannot be read')

    def test_a_linked_worktree_is_proved_by_both_links(self):
        inside, outside = self.repo / '.claude' / 'worktrees' / 'x', self.base / 'outside'
        git('-C', self.repo, 'worktree', 'add', '-q', '--detach', inside)
        git('-C', self.repo, 'worktree', 'add', '-q', '--detach', outside)
        for path in (inside, outside):
            self.assertEqual(place(path), ('worktree', self.repo / '.git'))
        # Git before 2.48 has no relative links; then this is the absolute form again.
        relative = self.base / 'relative'
        try:
            git('-C', self.repo, '-c', 'worktree.useRelativePaths=true', 'worktree', 'add', '-q', '--detach', relative)
        except subprocess.CalledProcessError:
            git('-C', self.repo, 'worktree', 'add', '-q', '--detach', relative)
        self.assertEqual(place(relative), ('worktree', self.repo / '.git'))

    def test_a_worktree_that_was_moved_by_hand_is_refused_until_git_repairs_it(self):
        first, second = self.base / 'first', self.base / 'second'
        git('-C', self.repo, 'worktree', 'add', '-q', '--detach', first)
        first.rename(second)
        self.refused(second, 'does not name it back')
        git('-C', second, 'worktree', 'repair')
        self.assertEqual(place(second)[0], 'worktree')

    def test_a_pointer_to_another_repository_is_refused(self):
        linked = self.base / 'linked'
        git('-C', self.private, 'worktree', 'add', '-q', '--detach', linked)
        git('-C', self.private, 'submodule', '--quiet', 'add', self.repo, 'module')
        targets = {'the repository': self.private / '.git',
                   'its worktree entry': self.private / '.git' / 'worktrees' / 'linked',
                   'its submodule': self.private / '.git' / 'modules' / 'module'}
        for name, target in targets.items():
            for configured in (False, True):
                with self.subTest(name, configured=configured):
                    self.refused(self.pointer(target, f'p-{name}-{configured}'), 'does not name it back',
                                 configured=configured)

    def test_a_pointer_is_refused_without_opening_a_file_of_the_place_it_names(self):
        code = ('import sys\nfrom agent_braid.git_place import place, Elsewhere\n'
                'def audit(event, args):\n'
                '    if event == "open" and str(args[0]).startswith(sys.argv[2]):\n        print(args[0])\n'
                'sys.addaudithook(audit)\n'
                'try:\n    place(sys.argv[1])\nexcept Elsewhere:\n    print("refused")\n')
        result = subprocess.run([sys.executable, '-B', '-c', code, str(self.pointer(self.private / '.git')),
                                 str(self.private)], capture_output=True, text=True,
                                cwd=Path(__file__).resolve().parents[1])
        self.assertEqual((result.stdout, result.stderr), ('refused\n', ''))

    def test_a_submodule_is_proved_by_the_configuration_of_its_git_directory(self):
        git('-C', self.repo, 'submodule', '--quiet', 'add', self.private, 'module')
        module = self.repo / 'module'
        self.assertEqual(place(module, configured=True), ('configured', self.repo / '.git' / 'modules' / 'module'))
        self.refused(module, 'does not name it back')

    def test_a_separate_git_directory_is_proved_once_its_owner_names_the_checkout(self):
        apart = self.repository('apart', '--separate-git-dir', self.base / 'data')
        self.refused(apart, 'does not name it back', configured=True)
        git('-C', apart, 'config', 'core.worktree', apart)
        self.assertEqual(place(apart, configured=True), ('configured', self.base / 'data'))
        self.refused(apart, 'does not name it back')
        # The same Git directory proves nothing for another directory.
        self.refused(self.pointer(self.base / 'data'), 'does not name it back', configured=True)
        for text in ('[core]\n\tworktree = "{}\\n"\n', '[other]\n\tworktree = {}\n', '[core "x"]\n\tworktree = {}\n',
                     '[core]\n\tworktree = {} # there\n', '[core]\n\tworktree = {}\n\tworktree = /\n',
                     '[core]\n\tworktree = "{}" x\n', '[core]\n\tworktree = "{}\n'):
            with self.subTest(text):
                (self.base / 'data' / 'config').write_text(text.format(apart))
                self.refused(apart, 'does not name it back', configured=True)

    def test_a_path_that_git_writes_in_quotes_is_read(self):
        """Git quotes a value with `#` or `;` in it; a value with an escape stays "not proved"."""
        apart = self.repository('a#part;x', '--separate-git-dir', self.base / 'data')
        git('-C', apart, 'config', 'core.worktree', apart)
        self.assertIn(f'worktree = "{apart}"', (self.base / 'data' / 'config').read_text())
        self.assertEqual(place(apart, configured=True), ('configured', self.base / 'data'))

    def test_a_git_directory_that_borrows_objects_is_refused(self):
        """`objects/info/alternates` makes Git read the objects of the place that it names."""
        for options in ((), ('--bare',)):
            borrower = self.base / f'borrower{len(options)}'
            git('clone', '-q', '--shared', *options, self.private, borrower)
            data = borrower if options else borrower / '.git'
            self.assertTrue((data / 'objects' / 'info' / 'alternates').is_file())
            linked = self.base / f'of-borrower{len(options)}'
            git('-C', borrower, 'worktree', 'add', '-q', '--detach', linked)
            for root in ((linked,) if options else (borrower, linked)):
                with self.subTest(root=root.name):
                    self.refused(root, 'borrows the objects of another place')
            # Git's own way to end the borrowing: copy the objects, then delete the file.
            git('-C', borrower, 'repack', '-a', '-d', '-q')
            (data / 'objects' / 'info' / 'alternates').unlink()
            self.assertEqual(place(linked), ('worktree', data))
        module_data = self.repo / '.git' / 'modules' / 'module'
        git('-C', self.repo, 'submodule', '--quiet', 'add', self.private, 'module')
        (module_data / 'objects' / 'info').mkdir(exist_ok=True)
        (module_data / 'objects' / 'info' / 'alternates').write_text(f'{self.private}/.git/objects\n')
        self.refused(self.repo / 'module', 'borrows the objects', configured=True)

    def test_a_link_below_the_refs_or_the_objects_is_refused(self):
        """Not only the four names at the top: `refs/heads` or `objects/pack` as a link reads another repository."""
        donor = self.private / '.git'
        git('-C', self.private, 'gc', '-q')
        for name in ('refs/heads', 'refs/heads/main', 'refs/tags', 'refs/remotes/x/y', 'objects/pack', 'objects/info',
                     'objects/ab', 'objects/pack/pack-1.pack', 'index', 'reftable', 'reftable/tables.list'):
            with self.subTest(name):
                borrowed = self.repository('sub-' + name.replace('/', '-'))
                target = borrowed / '.git' / name
                if target.is_dir():
                    target.rename(target.with_name(target.name + '.own'))
                else:
                    target.unlink(missing_ok=True)
                target.parent.mkdir(parents=True, exist_ok=True)
                target.symlink_to(donor / name)
                self.refused(borrowed, 'links to the Git data')
                linked = self.base / ('wt-' + name.replace('/', '-'))
                (linked / '.git').parent.mkdir()
                entry = borrowed / '.git' / 'worktrees' / 'w'
                entry.mkdir(parents=True)
                (linked / '.git').write_text(f'gitdir: {entry}\n')
                (entry / 'gitdir').write_text(f'{linked}/.git\n')
                (entry / 'commondir').write_text('../..\n')
                (entry / 'HEAD').write_text('ref: refs/heads/main\n')
                self.refused(linked, 'links to the Git data')
        # A link in the entry of the worktree itself.
        linked = self.base / 'own-entry'
        git('-C', self.repo, 'worktree', 'add', '-q', '--detach', linked)
        self.assertEqual(place(linked)[0], 'worktree')
        head = self.repo / '.git' / 'worktrees' / 'own-entry' / 'HEAD'
        head.unlink()
        head.symlink_to(donor / 'HEAD')
        self.refused(linked, 'links to the Git data')
        self.refused(self.repo, 'links to the Git data')  # a revision of the repository can name that entry
        head.unlink()
        head.write_text('ref: refs/heads/main\n')
        # Links that do not carry Git data stay accepted: shared hooks are common.
        hooks = self.repo / '.git' / 'hooks'
        if hooks.is_dir():
            hooks.rename(self.repo / '.git' / 'hooks.own')
        hooks.symlink_to(self.base)
        self.assertEqual(place(self.repo), ('own', self.repo / '.git'))

    def test_the_refusal_says_which_remedy_fits(self):
        def remedy(root):
            with self.assertRaises(Elsewhere) as caught:
                place(root, configured=True)
            return caught.exception.remedy

        first, second = self.base / 'first', self.base / 'second'
        git('-C', self.repo, 'worktree', 'add', '-q', '--detach', first)
        first.rename(second)
        self.assertEqual(remedy(second), 'repair')
        apart = self.repository('apart', '--separate-git-dir', self.base / 'data')
        self.assertEqual(remedy(apart), 'configure')
        borrower = self.base / 'borrower'
        git('clone', '-q', '--shared', self.private, borrower)
        self.assertEqual(remedy(borrower), 'dissociate')
        linked = self.repository('linked')
        (linked / '.git' / 'commondir').write_text(f'{self.private}/.git\n')
        self.assertIsNone(remedy(linked))
        whole = self.base / 'whole'
        whole.mkdir()
        (whole / '.git').symlink_to(self.private / '.git')
        self.assertIsNone(remedy(whole))
        (self.repo / '.git' / 'refs' / 'heads').rename(self.repo / '.git' / 'refs' / 'heads.own')
        (self.repo / '.git' / 'refs' / 'heads').symlink_to(self.private / '.git' / 'refs' / 'heads')
        self.assertIsNone(remedy(self.repo))
        self.assertIsNone(remedy(self.pointer(self.base / 'nowhere', 'dangling')))

    def test_a_pipe_in_place_of_a_link_file_does_not_block(self):
        def late(*_):
            raise AssertionError('the check waited on a pipe')

        self.addCleanup(signal.signal, signal.SIGALRM, signal.signal(signal.SIGALRM, late))
        self.addCleanup(signal.alarm, 0)
        for name in ('gitdir', 'commondir', 'config'):
            with self.subTest(name):
                target = self.base / f'data-{name}'
                target.mkdir()
                for other in ('gitdir', 'commondir'):
                    (target / other).write_text('x\n')
                (target / name).unlink(missing_ok=True)
                os.mkfifo(target / name)
                if name == 'config':
                    (target / 'gitdir').unlink(), (target / 'commondir').unlink()
                signal.alarm(5)
                with self.assertRaises(Elsewhere):
                    place(self.pointer(target, f'pipe-{name}'), configured=True)
                signal.alarm(0)

        pipe = self.base / 'data-config' / 'config'
        signal.alarm(5)
        with self.subTest('the pipe takes the place of the file after the look at it'), \
                mock.patch.object(Path, 'lstat', return_value=Path(__file__).stat()), self.assertRaises(OSError):
            git_place._text(pipe)
        signal.alarm(0)

    @unittest.skipIf(os.name == 'nt' or not getattr(os, 'geteuid', lambda: 1)(), 'needs a directory it cannot read')
    def test_a_directory_that_cannot_be_read_is_refused_with_that_reason(self):
        closed = self.repo / '.git' / 'objects' / 'closed'
        closed.mkdir()
        closed.chmod(0)
        self.addCleanup(closed.chmod, 0o700)
        self.refused(self.repo, 'links in it cannot be ruled out')

    def test_without_a_way_to_refuse_links_a_git_file_is_refused(self):
        """A platform whose Python has no `O_NOFOLLOW` cannot make the proof; that is a refusal, not an error."""
        linked = self.base / 'linked-worktree'
        git('-C', self.repo, 'worktree', 'add', '-q', '--detach', linked)
        with mock.patch.object(git_place, '_NO_FOLLOW', None):
            self.assertEqual(place(self.repo), ('own', self.repo / '.git'))
            self.refused(linked, 'cannot be read')

    def test_a_git_directory_that_borrows_the_data_of_another_place_is_refused(self):
        linked = self.repository('linked')
        (linked / '.git' / 'commondir').write_text(f'{self.private}/.git\n')
        self.refused(linked, 'commondir')
        for name in ('refs', 'objects', 'HEAD', 'packed-refs'):
            with self.subTest(name):
                borrowed = self.repository(f'borrowed-{name}')
                (self.private / '.git' / 'packed-refs').touch()
                target = borrowed / '.git' / name
                if target.is_dir():
                    target.rename(borrowed / '.git' / f'{name}.own')
                else:
                    target.unlink(missing_ok=True)
                target.symlink_to(self.private / '.git' / name)
                self.refused(borrowed, 'links to the Git data')
        whole = self.base / 'whole'
        whole.mkdir()
        (whole / '.git').symlink_to(self.private / '.git')
        self.refused(whole, 'a link or a special file')

    def test_what_is_not_a_checkout_is_refused(self):
        empty = self.base / 'empty'
        empty.mkdir()
        self.refused(empty, 'no .git entry')
        self.refused(self.pointer(self.base / 'nowhere', 'dangling'), 'does not exist', configured=True)
        for name, raw in (('text', b'not a link\n'), ('bytes', b'gitdir: \xff\xfe\n'), ('long', b'gitdir: ' + b'a' * 5000),
                          ('none', b'gitdir: \n'), ('nul', b'gitdir: a\0b\n')):
            with self.subTest(name):
                path = self.base / f'bad-{name}'
                path.mkdir()
                (path / '.git').write_bytes(raw)
                with self.assertRaises(Elsewhere):
                    place(path, configured=True)


if __name__ == '__main__':
    unittest.main()
