# SPDX-License-Identifier: AGPL-3.0-only
"""`git_place.place`: the kinds of checkout that Git itself links in both directions, and the ones it does not."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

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

    def test_a_checkout_with_its_own_git_directory(self):
        self.assertEqual(place(self.repo), ('own', self.repo / '.git'))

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
        for text in ('[core]\n\tworktree = "{}"\n', '[other]\n\tworktree = {}\n', '[core "x"]\n\tworktree = {}\n',
                     '[core]\n\tworktree = {} # there\n', '[core]\n\tworktree = {}\n\tworktree = /\n'):
            with self.subTest(text):
                (self.base / 'data' / 'config').write_text(text.format(apart))
                self.refused(apart, 'does not name it back', configured=True)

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
